from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
import argparse
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.app.repository import connect, create_schema
from backend.app.services.action_ontology import summarize_action_ontology
from backend.app.services.local_recipe_import import INGREDIENT_LEVELS, import_local_recipes, load_raw_recipes
from backend.app.services.normalization import normalize_ingredient_name
from backend.app.services.ontology import INGREDIENT_ONTOLOGY, classify_ingredient


REQUIRED_RAW_FIELDS = {"name", "aliases", "cuisine", "category", "ingredients", "methods", "difficulty", "time_minutes", "tags"}
BASELINE_ONTOLOGY_COVERAGE_PERCENTAGE = 89.02
BASELINE_METHOD_REPETITION_PERCENTAGE = 98.99


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def raw_ingredient_name(value: Any) -> str:
    if isinstance(value, dict):
        return str(value.get("name") or value.get("ingredient") or "").strip()
    return str(value).strip()


def raw_ingredient_canonical(value: Any) -> str | None:
    if isinstance(value, dict) and value.get("canonical") is not None:
        return str(value["canonical"]).strip() or None
    return None


def iter_raw_ingredients(recipe: dict[str, Any]):
    ingredients = recipe.get("ingredients", {})
    if not isinstance(ingredients, dict):
        return
    for level in INGREDIENT_LEVELS:
        values = ingredients.get(level, [])
        if isinstance(values, (str, dict)):
            values = [values]
        if not isinstance(values, list):
            continue
        for value in values:
            name = raw_ingredient_name(value)
            if name:
                yield level, name, raw_ingredient_canonical(value), value


def validate_raw_recipes(recipes: list[dict[str, Any]], source_file: Path) -> dict[str, Any]:
    error_records: list[dict[str, Any]] = []
    for index, recipe in enumerate(recipes, start=1):
        errors: list[str] = []
        missing = sorted(REQUIRED_RAW_FIELDS - set(recipe))
        if missing:
            errors.append(f"missing fields: {', '.join(missing)}")

        ingredients = recipe.get("ingredients")
        if not isinstance(ingredients, dict):
            errors.append("ingredients must be an object")
        else:
            core = ingredients.get("core")
            if not isinstance(core, list) or not core:
                errors.append("ingredients.core must be a non-empty list")
            elif any(not isinstance(item, dict) or not item.get("name") or not item.get("canonical") for item in core):
                errors.append("each ingredients.core item must contain name and canonical")
            for level in ("important", "seasoning", "oil"):
                values = ingredients.get(level)
                if values is not None and not isinstance(values, list):
                    errors.append(f"ingredients.{level} must be a list when present")
                if isinstance(values, list):
                    for item_index, item in enumerate(values, start=1):
                        if not isinstance(item, (str, dict)):
                            errors.append(f"ingredients.{level}[{item_index}] must be a string or object")
                        elif isinstance(item, dict) and not item.get("name"):
                            errors.append(f"ingredients.{level}[{item_index}] object must contain name")

        methods = recipe.get("methods")
        if not isinstance(methods, list) or not methods:
            errors.append("methods must be a non-empty list")
        else:
            for method_index, method in enumerate(methods, start=1):
                if not isinstance(method, dict):
                    errors.append(f"methods[{method_index}] must be an object")
                    continue
                if "step" not in method:
                    errors.append(f"methods[{method_index}].step is required")
                if not method.get("action"):
                    errors.append(f"methods[{method_index}].action is required")
                if "duration_minutes" in method and not isinstance(method["duration_minutes"], (int, float)):
                    errors.append(f"methods[{method_index}].duration_minutes must be numeric when present")

        if errors:
            error_records.append({"index": index, "name": recipe.get("name", "unknown"), "errors": errors})

    failed = len(error_records)
    return {
        "source_file": str(source_file),
        "timestamp": utc_now(),
        "total": len(recipes),
        "passed": len(recipes) - failed,
        "failed": failed,
        "error_records": error_records,
    }


def ontology_coverage(recipes: list[dict[str, Any]], source_file: Path) -> tuple[dict[str, Any], list[dict[str, Any]], Counter[str]]:
    total = 0
    matched = 0
    unmatched: Counter[str] = Counter()
    canonical_counts: Counter[str] = Counter()
    source_canonical_by_name: dict[str, set[str]] = defaultdict(set)

    for recipe in recipes:
        for _level, name, source_canonical, _raw in iter_raw_ingredients(recipe):
            total += 1
            canonical = normalize_ingredient_name(name)
            canonical_counts[canonical] += 1
            if source_canonical:
                source_canonical_by_name[canonical].add(source_canonical)
            if classify_ingredient(canonical):
                matched += 1
            else:
                unmatched[canonical] += 1

    candidates = [
        {
            "ingredient_name": name,
            "canonical": ", ".join(sorted(source_canonical_by_name.get(name, []))) or name,
            "suggested_mapping": suggest_mapping(name, source_canonical_by_name.get(name, set())),
            "reason": f"Appears {count} time(s) after normalization but is not present in current ingredient ontology.",
        }
        for name, count in unmatched.most_common()
    ]
    report = {
        "source_file": str(source_file),
        "timestamp": utc_now(),
        "total_ingredients": total,
        "matched_canonical_ingredients": matched,
        "unmatched_ingredients": [{"ingredient_name": name, "count": count} for name, count in unmatched.most_common()],
        "coverage_percentage": round((matched / total * 100), 2) if total else 0.0,
    }
    return report, candidates, canonical_counts


def suggest_mapping(name: str, source_canonicals: set[str]) -> str:
    if name in INGREDIENT_ONTOLOGY:
        return name
    hints = []
    if source_canonicals:
        hints.append(f"source canonical: {', '.join(sorted(source_canonicals))}")
    if "鸡" in name and "鸡肉" in INGREDIENT_ONTOLOGY:
        hints.append("nearest existing broader ingredient: 鸡肉")
    elif "猪" in name and "猪肉" in INGREDIENT_ONTOLOGY:
        hints.append("nearest existing broader ingredient: 猪肉")
    elif "牛" in name and "牛肉" in INGREDIENT_ONTOLOGY:
        hints.append("nearest existing broader ingredient: 牛肉")
    elif "鱼" in name and "鲈鱼" in INGREDIENT_ONTOLOGY:
        hints.append("check seafood ontology family")
    return "; ".join(hints) or f"add or map canonical ingredient: {name}"


def duplicate_report(recipes: list[dict[str, Any]]) -> dict[str, Any]:
    names = Counter(str(recipe.get("name", "")).strip() for recipe in recipes if str(recipe.get("name", "")).strip())
    alias_to_recipes: dict[str, list[str]] = defaultdict(list)
    for recipe in recipes:
        recipe_name = str(recipe.get("name", "")).strip()
        aliases = recipe.get("aliases", [])
        if isinstance(aliases, list):
            for alias in aliases:
                alias_text = str(alias).strip()
                if alias_text:
                    alias_to_recipes[alias_text].append(recipe_name)
    return {
        "duplicate_names": [{"name": name, "count": count} for name, count in names.items() if count > 1],
        "duplicate_aliases": [
            {"alias": alias, "recipes": sorted(set(recipe_names)), "count": len(recipe_names)}
            for alias, recipe_names in sorted(alias_to_recipes.items())
            if len(recipe_names) > 1
        ],
        "name_alias_collisions": [
            {"value": alias, "recipes": sorted(set(recipe_names + ([alias] if alias in names else [])))}
            for alias, recipe_names in sorted(alias_to_recipes.items())
            if alias in names
        ],
    }


def quality_report(recipes: list[dict[str, Any]], canonical_counts: Counter[str]) -> dict[str, Any]:
    actions: list[str] = []
    cuisine_counter: Counter[str] = Counter()
    category_counter: Counter[str] = Counter()
    for recipe in recipes:
        methods = recipe.get("methods", [])
        if isinstance(methods, list):
            for method in methods:
                if isinstance(method, dict) and method.get("action"):
                    actions.append(str(method["action"]).strip())
        for value in recipe.get("cuisine", []) if isinstance(recipe.get("cuisine"), list) else [recipe.get("cuisine")]:
            if value:
                cuisine_counter[str(value).strip()] += 1
        for value in recipe.get("category", []) if isinstance(recipe.get("category"), list) else [recipe.get("category")]:
            if value:
                category_counter[str(value).strip()] += 1

    action_counts = Counter(actions)
    repeated_actions = sum(count for count in action_counts.values() if count > 1)
    return {
        "duplicates": duplicate_report(recipes),
        "template_detection": {
            "total_actions": len(actions),
            "unique_actions": len(action_counts),
            "repeated_action_instances": repeated_actions,
            "repeated_ratio": round(repeated_actions / len(actions), 4) if actions else 0.0,
            "high_frequency_actions": [
                {"action": action, "count": count, "ratio": round(count / len(actions), 4)}
                for action, count in action_counts.most_common(20)
            ],
        },
        "ingredient_quality": {
            "top_20_canonical_ingredients": [
                {"canonical": name, "count": count}
                for name, count in canonical_counts.most_common(20)
            ],
        },
        "category_quality": {
            "cuisine_distribution": [{"cuisine": name, "count": count} for name, count in cuisine_counter.most_common()],
            "category_distribution": [{"category": name, "count": count} for name, count in category_counter.most_common()],
        },
    }


def load_previous_missing_candidates(reports_dir: Path) -> tuple[list[dict[str, Any]], str | None]:
    path = reports_dir / "missing_ingredient_candidates.json"
    candidates = load_candidate_file(path)
    if candidates:
        return candidates, str(path)

    fallback = reports_dir / "missing_ingredient_candidates_full_pipeline.json"
    candidates = load_candidate_file(fallback)
    if candidates:
        return candidates, str(fallback)

    mapping_path = reports_dir / "ingredient_mapping_patch.json"
    if mapping_path.exists():
        data = json.loads(mapping_path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("mappings"), list):
            return [
                {
                    "ingredient_name": item.get("ingredient_name"),
                    "canonical": item.get("source_canonical"),
                }
                for item in data["mappings"]
            ], str(mapping_path)
    return [], None


def load_candidate_file(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and isinstance(data.get("candidates"), list):
        return data["candidates"]
    return []


def ingredient_mapping_patch(previous_missing: list[dict[str, Any]], source_report: str | None) -> dict[str, Any]:
    mappings: list[dict[str, Any]] = []
    for item in previous_missing:
        ingredient_name = str(item.get("ingredient_name") or item.get("name") or "").strip()
        if not ingredient_name:
            continue
        normalized = normalize_ingredient_name(ingredient_name)
        info = classify_ingredient(normalized)
        mappings.append(
            {
                "ingredient_name": ingredient_name,
                "source_canonical": item.get("canonical"),
                "normalized_name": normalized,
                "mapped_canonical": info.get("canonical") if info else None,
                "category": info.get("category") if info else None,
                "status": "mapped" if info else "unmapped",
                "reason": "Mapped through updated ingredient ontology or alias index." if info else "Still missing from ingredient ontology.",
            }
        )
    return {
        "timestamp": utc_now(),
        "source_report": source_report,
        "total_candidates": len(mappings),
        "mapped": sum(1 for item in mappings if item["status"] == "mapped"),
        "unmapped": sum(1 for item in mappings if item["status"] == "unmapped"),
        "mappings": mappings,
    }


def summarized_import_report(full_report: dict[str, Any]) -> dict[str, Any]:
    validation_errors = [
        {
            "index": item.get("index"),
            "name": item.get("name"),
            "errors": item.get("validation", {}).get("errors", []),
            "warnings": item.get("validation", {}).get("warnings", []),
        }
        for item in full_report.get("failed_records", [])
    ]
    ontology_errors = [
        {"ingredient_name": name}
        for name in full_report.get("all_input_ontology_coverage", {}).get("unmapped_ingredients", [])
    ]
    return {
        "source_file": full_report.get("source_file"),
        "timestamp": full_report.get("timestamp"),
        "mode": full_report.get("mode"),
        "total_recipes": full_report.get("total_recipes"),
        "success": full_report.get("success"),
        "failed": full_report.get("failed"),
        "duplicate": len(full_report.get("duplicate_recipes", [])),
        "validation_errors": validation_errors,
        "ontology_errors": ontology_errors,
        "duplicate_recipes": full_report.get("duplicate_recipes", []),
        "validation_warnings_count": len(full_report.get("validation_warnings", [])),
        "full_pipeline_report": full_report,
    }


def issue_report(
    validation_report: dict[str, Any],
    ontology_report: dict[str, Any],
    import_report: dict[str, Any],
    data_quality: dict[str, Any],
    action_report: dict[str, Any],
) -> str:
    issues: list[tuple[str, str, str]] = []
    duplicate_validation_errors = [
        item
        for item in import_report["validation_errors"]
        if item["errors"] and all("duplicate ingredient names" in error for error in item["errors"])
    ]
    other_validation_errors = [item for item in import_report["validation_errors"] if item not in duplicate_validation_errors]
    if duplicate_validation_errors:
        failed_names = ", ".join(item["name"] for item in duplicate_validation_errors)
        issues.append(
            (
                "D. data quality issue",
                "Duplicate canonical ingredients within a level",
                f"{len(duplicate_validation_errors)} recipe(s) failed the canonical duplicate rule: {failed_names}.",
            )
        )
    if other_validation_errors:
        issues.append(("B. schema mismatch", "Import validation failures", f"{len(other_validation_errors)} recipe(s) failed local import validation for non-duplicate reasons."))
    if ontology_report["unmatched_ingredients"]:
        issues.append(("C. ontology missing", "Unmatched ingredients", f"{len(ontology_report['unmatched_ingredients'])} canonical ingredient(s) are not covered by ontology."))
    if validation_report["failed"]:
        issues.append(("B. schema mismatch", "Raw JSON validation failures", f"{validation_report['failed']} recipe(s) failed the production raw schema check."))

    template = data_quality["template_detection"]
    if template["repeated_ratio"] >= 0.25:
        issues.append(("D. data quality issue", "Repeated method actions", f"{template['repeated_ratio']:.2%} of action instances are repeated."))

    duplicates = data_quality["duplicates"]
    if duplicates["duplicate_names"] or duplicates["duplicate_aliases"] or duplicates["name_alias_collisions"]:
        issues.append(("D. data quality issue", "Duplicate name or alias signals", "Duplicate records or alias collisions were detected."))

    lines = [
        "# Production Recipe Ingestion Issue Report",
        "",
        f"- Generated at: {utc_now()}",
        f"- Total recipes: {validation_report['total']}",
        f"- Raw schema passed: {validation_report['passed']}",
        f"- Dry-run import success: {import_report['success']}",
        f"- Dry-run import failed: {import_report['failed']}",
        f"- Ontology coverage: {ontology_report['coverage_percentage']}%",
        f"- Action type coverage: {action_report['action_type_coverage']['coverage_percentage']}%",
        f"- Structured action mapping coverage: {action_report['structured_action_mapping']['coverage_percentage']}%",
        "",
        "## Current Import Data Flow",
        "",
        "1. `scripts/import_local_recipes.py` loads a JSON array or `{ recipes: [...] }` object.",
        "2. `backend.app.services.local_recipe_import.import_local_recipes` seeds ingredient ontology, normalizes raw recipes, validates them, and optionally writes to SQLite.",
        "3. `normalize_local_recipe` converts source fields into the frozen internal recipe schema: `name`, `ingredients`, `methods`, `actions`, `flow`, `time_minutes`, `difficulty`, and `flavor_profile`.",
        "4. `validation.validate_recipe` checks required internal fields, ingredient levels, action fields, duplicate ingredients, and flow.",
        "5. `ontology.classify_ingredient` provides in-memory canonical ingredient coverage; `recipe_import.merge_recipe_ontology` and `repository.import_recipe` handle storage when not in dry-run mode.",
        "6. `/recipes/import` is a separate API path for LLM generation from recipe names and is not the right entry point for this local production JSON file.",
        "",
        "## File Placement",
        "",
        "- New source file: `backend/recipes_200_production_cleaned.json`",
        "- Generated reports: `backend/reports/`",
        "- Recommended dry-run command: `python scripts/import_local_recipes.py --file backend/recipes_200_production_cleaned.json --db /tmp/recipe_ingestion_200_cleaned.db --report backend/reports/recipe_import_report_200_cleaned_full.json --ontology-report backend/reports/ontology_coverage_report.json --missing-candidates backend/reports/missing_ingredient_candidates_raw_pipeline.json --dry-run`",
        "",
        "## Issue Classification",
        "",
    ]
    if not issues:
        lines.append("- No blocking issues found.")
    else:
        for category, title, detail in issues:
            lines.append(f"- **{category}: {title}** - {detail}")

    lines.extend(
        [
            "",
            "## Data Quality Summary",
            "",
            f"- Duplicate names: {len(duplicates['duplicate_names'])}",
            f"- Duplicate aliases: {len(duplicates['duplicate_aliases'])}",
            f"- Name/alias collisions: {len(duplicates['name_alias_collisions'])}",
            f"- Action repeated ratio: {template['repeated_ratio']:.2%}",
            f"- Action ontology coverage: {action_report['action_type_coverage']['covered_count']}/{action_report['action_type_coverage']['ontology_count']}",
            f"- Structured action signatures: {action_report['action_diversity']['distinct_action_signatures']}",
            f"- Normalized primary-action entropy: {action_report['action_diversity']['normalized_primary_action_entropy']}",
            "- Top repeated actions:",
        ]
    )
    for item in template["high_frequency_actions"][:10]:
        lines.append(f"  - {item['action']}: {item['count']}")
    lines.extend(["", "## Next Step Suggestions", ""])
    if ontology_report["unmatched_ingredients"]:
        lines.append("- Review `missing_ingredient_candidates.json` before changing ontology; most failures are coverage gaps, not importer crashes.")
    else:
        lines.append("- Keep `ingredient_mapping_patch.json` with this ingestion run; it records how the previous missing ingredients are now covered.")
    lines.append("- Review high-frequency method actions to decide which are acceptable shared cooking patterns versus generated templates.")
    lines.append("- Keep this file in `backend/` or move future production fixtures to a dedicated backend fixture directory with the same CLI input path pattern.")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit production recipe JSON ingestion and write reproducible reports.")
    parser.add_argument("--file", type=Path, default=ROOT / "backend" / "recipes_200_production_cleaned.json")
    parser.add_argument("--reports-dir", type=Path, default=ROOT / "backend" / "reports")
    args = parser.parse_args()

    recipes = load_raw_recipes(args.file)
    args.reports_dir.mkdir(parents=True, exist_ok=True)
    previous_missing, previous_missing_source = load_previous_missing_candidates(args.reports_dir)

    validation = validate_raw_recipes(recipes, args.file)
    ontology, missing_candidates, canonical_counts = ontology_coverage(recipes, args.file)
    action_report = summarize_action_ontology(recipes)
    action_report["comparison"] = {
        "before": {"raw_method_repetition_percentage": BASELINE_METHOD_REPETITION_PERCENTAGE},
        "after": {
            "raw_method_repetition_percentage": round(action_report["raw_method_repetition_ratio"] * 100, 2),
            "structured_action_mapping_coverage_percentage": action_report["structured_action_mapping"]["coverage_percentage"],
            "action_type_coverage_percentage": action_report["action_type_coverage"]["coverage_percentage"],
            "normalized_primary_action_entropy": action_report["action_diversity"]["normalized_primary_action_entropy"],
        },
        "note": "Raw text repetition is unchanged because the production recipe JSON was not rewritten.",
    }

    with tempfile.NamedTemporaryFile(suffix=".db") as db_file:
        with connect(Path(db_file.name)) as conn:
            create_schema(conn)
            full_import = import_local_recipes(conn, recipes, source_file=args.file, dry_run=True)

    import_report = summarized_import_report(full_import)
    data_quality = quality_report(recipes, canonical_counts)
    raw_validation_pass_rate = round(validation["passed"] / validation["total"] * 100, 2) if validation["total"] else 0.0
    import_validation_pass_rate = round(import_report["success"] / import_report["total_recipes"] * 100, 2) if import_report["total_recipes"] else 0.0
    ontology["comparison"] = {
        "before_coverage_percentage": BASELINE_ONTOLOGY_COVERAGE_PERCENTAGE,
        "after_coverage_percentage": ontology["coverage_percentage"],
        "percentage_point_change": round(ontology["coverage_percentage"] - BASELINE_ONTOLOGY_COVERAGE_PERCENTAGE, 2),
    }
    import_report["intelligence_comparison"] = {
        "ontology_coverage_percentage": {
            "before": BASELINE_ONTOLOGY_COVERAGE_PERCENTAGE,
            "after": ontology["coverage_percentage"],
        },
        "raw_method_repetition_percentage": {
            "before": BASELINE_METHOD_REPETITION_PERCENTAGE,
            "after": round(action_report["raw_method_repetition_ratio"] * 100, 2),
        },
        "structured_action_mapping_coverage_percentage": action_report["structured_action_mapping"]["coverage_percentage"],
        "action_type_coverage_percentage": action_report["action_type_coverage"]["coverage_percentage"],
        "raw_schema_validation_pass_rate_percentage": raw_validation_pass_rate,
        "import_validation_pass_rate_percentage": import_validation_pass_rate,
    }

    outputs = {
        "recipe_validation_report.json": validation,
        "ontology_coverage_report.json": ontology,
        "missing_ingredient_candidates.json": missing_candidates,
        "ingredient_mapping_patch.json": ingredient_mapping_patch(previous_missing, previous_missing_source),
        "recipe_action_ontology_report.json": action_report,
        "recipe_import_report_200_cleaned.json": import_report,
        "data_quality_report.json": data_quality,
    }
    for filename, payload in outputs.items():
        (args.reports_dir / filename).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    (args.reports_dir / "issue_report.md").write_text(
        issue_report(validation, ontology, import_report, data_quality, action_report),
        encoding="utf-8",
    )
    print(json.dumps(
        {
            "reports_dir": str(args.reports_dir),
            "total": validation["total"],
            "validation_passed": validation["passed"],
            "import_success": import_report["success"],
            "import_failed": import_report["failed"],
            "ontology_coverage_percentage": ontology["coverage_percentage"],
            "repeated_action_ratio": data_quality["template_detection"]["repeated_ratio"],
            "action_type_coverage_percentage": action_report["action_type_coverage"]["coverage_percentage"],
        },
        ensure_ascii=False,
        indent=2,
    ))


if __name__ == "__main__":
    main()
