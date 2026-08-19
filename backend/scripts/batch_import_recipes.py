from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import uuid
import os
from pathlib import Path
import sqlite3
import sys
import time
from typing import Any
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.app.repository import connect, create_schema
from backend.app.services.llm_client import generate_recipes_with_llm, get_llm_call_metrics, reset_llm_call_metrics
from backend.app.services.recipe_import import process_generated_recipes, seed_ingredient_ontology
from backend.app.services.ontology import classify_ingredient


RETRY_STATUS_CODES = {524, 429, 500, 503}
RUN_RETRY_EVENTS: list[dict[str, Any]] = []


def load_recipe_names(path: Path) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not all(isinstance(item, str) for item in data):
        raise ValueError("Recipe seed file must be a JSON array of recipe names")
    names = [item.strip() for item in data if item.strip()]
    if not names:
        raise ValueError("Recipe seed file did not contain any recipe names")
    return names


def ontology_snapshot(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT i.id, i.name, COALESCE(o.category, i.group_name, '未分类') AS category,
               COALESCE(o.flavor_profile, '[]') AS flavor_profile
        FROM ingredients i
        LEFT JOIN ingredient_ontology o ON o.ingredient_id = i.id
        """
    ).fetchall()
    snapshot: dict[str, dict[str, Any]] = {}
    for row in rows:
        aliases = [
            item["alias"]
            for item in conn.execute("SELECT alias FROM ingredient_aliases WHERE ingredient_id = ? ORDER BY alias", (row["id"],)).fetchall()
        ]
        substitutes = [
            item["name"]
            for item in conn.execute(
                """
                SELECT s.name
                FROM ingredient_global_substitutions gs
                JOIN ingredients s ON s.id = gs.substitute_id
                WHERE gs.ingredient_id = ?
                ORDER BY s.name
                """,
                (row["id"],),
            ).fetchall()
        ]
        snapshot[row["name"]] = {
            "category": row["category"],
            "aliases": aliases,
            "substitutes": substitutes,
            "flavor_profile": json.loads(row["flavor_profile"] or "[]"),
        }
    return snapshot


def diff_ontology(before: dict[str, dict[str, Any]], after: dict[str, dict[str, Any]]) -> tuple[list[str], list[dict[str, Any]]]:
    new_ingredients = sorted(set(after) - set(before))
    updated: list[dict[str, Any]] = []
    for name in sorted(set(before).intersection(after)):
        changes: dict[str, Any] = {}
        for field in ("aliases", "substitutes", "flavor_profile"):
            added = sorted(set(after[name].get(field, [])) - set(before[name].get(field, [])))
            if added:
                changes[f"added_{field}"] = added
        if before[name].get("category") != after[name].get("category"):
            changes["category"] = {"before": before[name].get("category"), "after": after[name].get("category")}
        if changes:
            updated.append({"name": name, **changes})
    return new_ingredients, updated


def chunked(items: list[str], batch_size: int) -> list[list[str]]:
    if batch_size < 1:
        raise ValueError("batch_size must be >= 1")
    return [items[index:index + batch_size] for index in range(0, len(items), batch_size)]


def should_retry(exc: Exception) -> bool:
    return isinstance(exc, HTTPError) and exc.code in RETRY_STATUS_CODES


def exc_attr(exc: Exception, name: str) -> Any:
    return getattr(exc, "__dict__", {}).get(name)


def retry_wait_seconds(retry_count: int) -> int:
    return min(30, 2 ** max(0, retry_count - 1) * 3)


def error_type(exc: Exception) -> str:
    custom_error_type = exc_attr(exc, "error_type")
    if custom_error_type:
        return str(custom_error_type)
    if isinstance(exc, HTTPError):
        return f"HTTP_{exc.code}"
    return type(exc).__name__


def record_retry_event(names: list[str], exc: Exception, retry_count: int, strategy: str) -> None:
    RUN_RETRY_EVENTS.append(
        {
            "names": names,
            "error_type": error_type(exc),
            "retry_count": retry_count,
            "strategy": strategy,
            "batch_stage": exc_attr(exc, "batch_stage"),
            "timeout_stage": exc_attr(exc, "timeout_stage"),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )


def failure_record(name: str, exc: Exception, retry_count: int) -> dict[str, Any]:
    record = {
        "name": name,
        "recipe": None,
        "error_type": error_type(exc),
        "retry_count": retry_count,
        "failed_recipe": name,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "batch_stage": exc_attr(exc, "batch_stage"),
        "timeout_stage": exc_attr(exc, "timeout_stage"),
        "validation": {
            "valid": False,
            "errors": [f"LLM generation failed: {type(exc).__name__}: {exc}"],
            "warnings": [],
        },
    }
    if exc_attr(exc, "expected") is not None:
        record["expected"] = exc_attr(exc, "expected")
    if exc_attr(exc, "received") is not None:
        record["received"] = exc_attr(exc, "received")
    return record


def append_generation_failures(result: dict[str, Any], failures: list[dict[str, Any]]) -> dict[str, Any]:
    if not failures:
        return result
    result["failed"].extend(failures)
    result["failed_count"] = len(result["failed"])
    return result


def generate_with_retry(names: list[str], model: str | None, max_retries: int = 3) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    attempt = 0
    while True:
        try:
            return generate_recipes_with_llm(names, model=model), []
        except Exception as exc:
            attempt += 1
            if isinstance(exc, HTTPError) and exc.code == 524:
                record_retry_event(names, exc, attempt, "retry_original_batch")
                return generate_after_524(names, model, exc)
            if attempt > max_retries or not should_retry(exc):
                raise
            wait_seconds = retry_wait_seconds(attempt)
            print(f"Batch retry {attempt}/{max_retries} after HTTP {exc.code}; waiting {wait_seconds}s")
            time.sleep(wait_seconds)


def generate_after_524(names: list[str], model: str | None, first_exc: HTTPError) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    wait_seconds = retry_wait_seconds(1)
    print(f"Batch retry 1/3 after HTTP 524; waiting {wait_seconds}s")
    time.sleep(wait_seconds)
    try:
        return generate_recipes_with_llm(names, model=model), []
    except Exception as second_exc:
        if not isinstance(second_exc, HTTPError) or second_exc.code != 524:
            if should_retry(second_exc):
                raise second_exc
            return [], [failure_record(name, second_exc, 2) for name in names]
        second_524 = second_exc
        record_retry_event(names, second_524, 2, "split_half_batches")

    if len(names) <= 1:
        return [], [failure_record(name, second_524, 2) for name in names]

    midpoint = max(1, len(names) // 2)
    generated: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    for half in (names[:midpoint], names[midpoint:]):
        try:
            generated.extend(generate_recipes_with_llm(half, model=model))
        except Exception as half_exc:
            if isinstance(half_exc, HTTPError) and half_exc.code == 524:
                record_retry_event(half, half_exc, 3, "single_recipe_retry")
                for name in half:
                    try:
                        generated.extend(generate_recipes_with_llm([name], model=model))
                    except Exception as single_exc:
                        failures.append(failure_record(name, single_exc, 3))
            else:
                failures.extend(failure_record(name, half_exc, 2) for name in half)
    return generated, failures


def failed_batch_result(names: list[str], exc: Exception) -> dict[str, Any]:
    return {
        "dry_run": True,
        "requested": names,
        "imported_count": 0,
        "failed_count": len(names),
        "imported": [],
        "failed": [
            failure_record(name, exc, 0)
            for name in names
        ],
    }


def empty_import_result(names: list[str]) -> dict[str, Any]:
    return {
        "dry_run": False,
        "requested": names,
        "imported_count": 0,
        "failed_count": 0,
        "imported": [],
        "failed": [],
    }


def summarize_batch(index: int, total: int, dry_run_result: dict[str, Any], import_result: dict[str, Any] | None) -> None:
    result = import_result or dry_run_result
    imported_names = [item["name"] for item in result["imported"]]
    failed_names = [item["name"] for item in dry_run_result["failed"]]
    if import_result:
        failed_names.extend(item["name"] for item in import_result["failed"])
    failed_names = sorted(set(failed_names))
    print(f"Batch {index}/{total} completed")
    print("Imported:", ", ".join(imported_names) if imported_names else "-")
    print("Failed:", ", ".join(failed_names) if failed_names else "-")


def iter_imported_items(batch_reports: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        item
        for batch in batch_reports
        for item in batch["dry_run_review"]["imported"]
    ]


def iter_failed_items(batch_reports: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        item
        for batch in batch_reports
        for item in batch["dry_run_review"]["failed"] + ((batch["import_result"] or {"failed": []})["failed"])
    ]


def ontology_match_rate(batch_reports: list[dict[str, Any]]) -> float:
    total = 0
    matched = 0
    for item in iter_imported_items(batch_reports):
        ingredients = item.get("recipe", {}).get("ingredients", {})
        for level in ("core", "important", "seasoning", "oil"):
            for ingredient in ingredients.get(level, []):
                total += 1
                if classify_ingredient(str(ingredient)):
                    matched += 1
    return round(matched / total, 4) if total else 0.0


def validation_warning_count(batch_reports: list[dict[str, Any]]) -> int:
    return sum(
        len(item.get("validation", {}).get("warnings", []))
        for item in iter_imported_items(batch_reports) + iter_failed_items(batch_reports)
    )


def summarize_llm_metrics() -> dict[str, Any]:
    calls = get_llm_call_metrics()
    skeleton = [item for item in calls if item.get("stage") == "skeleton"]
    enrichment = [item for item in calls if item.get("stage") == "enrichment"]
    stage_timeouts: dict[str, int] = {}
    for item in calls:
        timeout_stage = item.get("timeout_stage")
        if timeout_stage:
            stage_timeouts[str(timeout_stage)] = stage_timeouts.get(str(timeout_stage), 0) + 1
    return {
        "skeleton_latency": round(sum(item.get("latency_seconds", 0) for item in skeleton), 3),
        "enrichment_latency": round(sum(item.get("latency_seconds", 0) for item in enrichment), 3),
        "total_latency": round(sum(item.get("latency_seconds", 0) for item in calls), 3),
        "estimated_tokens": sum(item.get("total_tokens") or 0 for item in calls) or None,
        "stage_timeouts": stage_timeouts,
        "calls": calls,
    }


def build_import_metrics(run_id: str, names: list[str], batch_reports: list[dict[str, Any]]) -> dict[str, Any]:
    failed_items = iter_failed_items(batch_reports)
    timeout_count = sum(1 for item in failed_items if item.get("error_type") == "HTTP_524")
    timeout_stages: dict[str, int] = {}
    for item in failed_items:
        timeout_stage = item.get("timeout_stage")
        if timeout_stage:
            timeout_stages[str(timeout_stage)] = timeout_stages.get(str(timeout_stage), 0) + 1
    retry_count = len(RUN_RETRY_EVENTS)
    return {
        "run_id": run_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "recipes_total": len(names),
        "recipes_success": len(iter_imported_items(batch_reports)),
        "recipes_failed": len({item.get("name") for item in failed_items}),
        "retry_count": retry_count,
        "timeout_count": timeout_count,
        "timeout_stages": timeout_stages,
        "ontology_match_rate": ontology_match_rate(batch_reports),
        "validation_warning_count": validation_warning_count(batch_reports),
        "llm": summarize_llm_metrics(),
        "retry_events": RUN_RETRY_EVENTS,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Batch import recipe names into the Kitchen recipe knowledge base.")
    parser.add_argument("input", type=Path, help="JSON file containing an array of recipe names")
    parser.add_argument("--db", type=Path, default=ROOT / "backend" / "kitchen.db")
    parser.add_argument("--model", default=None)
    parser.add_argument("--dry-run", action="store_true", help="Generate and validate recipes but do not insert into SQLite")
    parser.add_argument("--batch-size", type=int, default=3, help="Number of recipe names per LLM request")
    parser.add_argument("--report", type=Path, default=ROOT / "data" / "recipe_import_report_20.json")
    parser.add_argument("--request-timeout", type=int, default=None, help="LLM request timeout in seconds")
    args = parser.parse_args()
    if args.request_timeout is not None:
        os.environ["KITCHEN_LLM_REQUEST_TIMEOUT_SECONDS"] = str(args.request_timeout)
    run_id = uuid.uuid4().hex
    RUN_RETRY_EVENTS.clear()
    reset_llm_call_metrics()

    names = load_recipe_names(args.input)
    batches = chunked(names, args.batch_size)
    with connect(args.db) as conn:
        create_schema(conn)
        seed_ingredient_ontology(conn)
        before = ontology_snapshot(conn)
        batch_reports: list[dict[str, Any]] = []

        for batch_index, batch_names in enumerate(batches, start=1):
            print(f"Batch {batch_index}/{len(batches)} started: {', '.join(batch_names)}")
            try:
                generated, generation_failures = generate_with_retry(batch_names, model=args.model)
                dry_run_result = process_generated_recipes(conn, batch_names, generated, dry_run=True)
                dry_run_result = append_generation_failures(dry_run_result, generation_failures)
                import_result = None if args.dry_run else process_generated_recipes(conn, batch_names, generated, dry_run=False)
            except Exception as exc:
                dry_run_result = failed_batch_result(batch_names, exc)
                import_result = None if args.dry_run else empty_import_result(batch_names)

            summarize_batch(batch_index, len(batches), dry_run_result, import_result)
            batch_reports.append(
                {
                    "batch": batch_index,
                    "names": batch_names,
                    "dry_run_review": dry_run_result,
                    "import_result": import_result,
                }
            )

        after = ontology_snapshot(conn)
        new_ingredients, updated_ontology = diff_ontology(before, after)

    imported_recipes = [
        item["name"]
        for batch in batch_reports
        for item in (batch["import_result"] or {"imported": []})["imported"]
    ]
    failed_recipes = sorted(
        set(
            item["name"]
            for batch in batch_reports
            for item in batch["dry_run_review"]["failed"] + ((batch["import_result"] or {"failed": []})["failed"])
        )
    )
    report = {
        "mode": "dry_run" if args.dry_run else "commit",
        "input": str(args.input),
        "requested_count": len(names),
        "batch_size": args.batch_size,
        "batch_count": len(batches),
        "batches": batch_reports,
        "imported_recipes": imported_recipes,
        "failed_recipes": failed_recipes,
        "new_ingredients": [] if args.dry_run else new_ingredients,
        "updated_ontology": [] if args.dry_run else updated_ontology,
    }

    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    metrics = build_import_metrics(run_id, names, batch_reports)
    metrics_path = args.report.with_name("import_metrics.json")
    metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Summary:")
    print(f"Imported recipes: {', '.join(imported_recipes) if imported_recipes else '-'}")
    print(f"Failed recipes: {', '.join(failed_recipes) if failed_recipes else '-'}")
    print(f"New ingredients: {len(report['new_ingredients'])}")
    print(f"Updated ontology: {len(report['updated_ontology'])}")
    print(f"Import report written to {args.report}")
    print(f"Import metrics written to {metrics_path}")


if __name__ == "__main__":
    main()
