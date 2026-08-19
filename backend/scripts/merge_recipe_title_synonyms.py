from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sqlite3
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.app.repository import connect


VERSION = "2026-08-19.title-synonyms.v1"
APPROVED_GROUPS = [
    {
        "canonical": "番茄炒蛋",
        "synonyms": ["番茄炒鸡蛋"],
        "reason": "鸡蛋与蛋是标题中的同义表达，核心食材和步骤一致。",
    },
    {
        "canonical": "紫菜蛋花汤",
        "synonyms": ["紫菜蛋汤"],
        "reason": "两条记录均为紫菜蛋花汤，蛋花只是成品形态的明确写法。",
    },
    {
        "canonical": "蒜蓉西兰花",
        "synonyms": ["蒜香西兰花"],
        "reason": "核心食材、蒜味特征和烹调流程一致，蒜香是描述性标题变体。",
    },
    {
        "canonical": "家烧黄鱼",
        "synonyms": ["家常烧黄鱼"],
        "reason": "家烧与家常烧是同义命名，主料和红烧流程一致。",
    },
]

MANUAL_REVIEW_GROUPS = [
    {
        "names": ["咕咾肉", "菠萝咕咾肉"],
        "reason": "当前数据高度相似，但菠萝既可能是传统组成，也可能是特指变体，保留独立记录。",
    },
    {
        "names": ["青椒炒肉", "辣椒炒肉"],
        "reason": "标题接近且当前主料重合，但辣椒品种、辣度和地域做法可能不同，不能自动视为同菜。",
    },
]


def merge_recipe_payload(
    canonical: dict[str, Any],
    merged: list[dict[str, Any]],
    *,
    reason: str,
    merged_at: str,
) -> dict[str, Any]:
    result = deepcopy(canonical)
    aliases = [item for item in result.get("aliases", []) if isinstance(item, str) and item]
    references = list(result.get("source", {}).get("references", []))
    merged_records: list[dict[str, Any]] = []

    for recipe in merged:
        aliases.append(recipe["name"])
        aliases.extend(item for item in recipe.get("aliases", []) if isinstance(item, str) and item)
        references.extend(recipe.get("source", {}).get("references", []))
        merged_records.append(
            {
                "name": recipe["name"],
                "source_type": recipe.get("source", {}).get("type"),
                "confidence": recipe.get("quality", {}).get("confidence"),
                "references": recipe.get("source", {}).get("references", []),
            }
        )

    result["aliases"] = sorted(set(aliases) - {result["name"]})
    source = result.setdefault("source", {})
    source["references"] = sorted(set(reference for reference in references if reference))
    source["merged_title_records"] = merged_records
    quality = result.setdefault("quality", {})
    maintenance = quality.setdefault("maintenance", {})
    maintenance["title_merge"] = {
        "version": VERSION,
        "merged_at": merged_at,
        "reason": reason,
        "merged_names": [recipe["name"] for recipe in merged],
        "content_policy": "canonical record retained; merged records preserved in the merge report",
    }
    return result


def _load_rows(conn: sqlite3.Connection) -> dict[str, sqlite3.Row]:
    return {
        row["name"]: row
        for row in conn.execute("SELECT id, name, raw_json FROM recipes ORDER BY name").fetchall()
    }


def build_candidate_report(rows: dict[str, sqlite3.Row]) -> dict[str, Any]:
    available = set(rows)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "version": VERSION,
        "approved": [
            group for group in APPROVED_GROUPS
            if group["canonical"] in available and all(name in available for name in group["synonyms"])
        ],
        "manual_review": [
            group for group in MANUAL_REVIEW_GROUPS if all(name in available for name in group["names"])
        ],
        "policy": "Only explicitly reviewed, high-certainty title synonyms are auto-merged.",
    }


def merge_database(db_path: Path, report_path: Path, apply: bool) -> dict[str, Any]:
    merged_at = datetime.now(timezone.utc).isoformat()
    with connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        rows = _load_rows(conn)
        candidates = build_candidate_report(rows)
        before_count = len(rows)
        operations: list[dict[str, Any]] = []

        for group in candidates["approved"]:
            canonical_row = rows[group["canonical"]]
            synonym_rows = [rows[name] for name in group["synonyms"]]
            canonical_recipe = json.loads(canonical_row["raw_json"])
            synonym_recipes = [json.loads(row["raw_json"]) for row in synonym_rows]
            merged_recipe = merge_recipe_payload(
                canonical_recipe,
                synonym_recipes,
                reason=group["reason"],
                merged_at=merged_at,
            )
            operations.append(
                {
                    "canonical": group["canonical"],
                    "canonical_id": canonical_row["id"],
                    "merged_names": group["synonyms"],
                    "merged_ids": [row["id"] for row in synonym_rows],
                    "reason": group["reason"],
                    "canonical_before": canonical_recipe,
                    "merged_records_before": synonym_recipes,
                    "canonical_after": merged_recipe,
                }
            )

        if apply and operations:
            backup = report_path.parent / "kitchen_before_title_merge.sqlite"
            shutil.copy2(db_path, backup)
            try:
                conn.execute("BEGIN")
                for operation in operations:
                    merged_recipe = operation["canonical_after"]
                    conn.execute(
                        "UPDATE recipes SET raw_json = ?, source_confidence = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                        (
                            json.dumps(merged_recipe, ensure_ascii=False),
                            float(merged_recipe.get("quality", {}).get("confidence", 0)),
                            operation["canonical_id"],
                        ),
                    )
                    for merged_id in operation["merged_ids"]:
                        conn.execute(
                            "UPDATE cooking_sessions SET recipe_id = ? WHERE recipe_id = ?",
                            (operation["canonical_id"], merged_id),
                        )
                        conn.execute("DELETE FROM recipes WHERE id = ?", (merged_id,))
                conn.commit()
            except Exception:
                conn.rollback()
                raise

        after_count = before_count - sum(len(item["merged_ids"]) for item in operations) if apply else before_count

    return {
        "generated_at": merged_at,
        "version": VERSION,
        "database": str(db_path),
        "mode": "apply" if apply else "dry_run",
        "before_recipe_count": before_count,
        "after_recipe_count": after_count,
        "merged_recipe_count": before_count - after_count,
        "merge_group_count": len(operations),
        "operations": operations,
        "manual_review": candidates["manual_review"],
        "traceability": {
            "database_backup": str(report_path.parent / "kitchen_before_title_merge.sqlite") if apply else None,
            "original_records_embedded_in_report": True,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Review and merge high-certainty recipe title synonyms.")
    parser.add_argument("--db", type=Path, default=ROOT / "backend" / "kitchen.db")
    parser.add_argument(
        "--candidates",
        type=Path,
        default=ROOT / "backend" / "reports" / "recipe_title_merge_candidates.json",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=ROOT / "backend" / "reports" / "recipe_title_merge_report.json",
    )
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    args.report.parent.mkdir(parents=True, exist_ok=True)
    with connect(args.db) as conn:
        candidates = build_candidate_report(_load_rows(conn))
    args.candidates.write_text(json.dumps(candidates, ensure_ascii=False, indent=2), encoding="utf-8")
    report = merge_database(args.db, args.report, args.apply)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "operations"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
