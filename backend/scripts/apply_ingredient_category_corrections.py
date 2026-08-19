from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CORRECTIONS = ROOT / "backend" / "data" / "ingredient_category_corrections.json"
DEFAULT_ONTOLOGY = ROOT / "backend" / "data" / "world_ingredient_ontology_patch.json"
DEFAULT_DB = ROOT / "backend" / "kitchen.db"
DEFAULT_REPORT = ROOT / "backend" / "reports" / "ingredient_category_reclassification_report.json"


def apply_corrections(
    correction_path: Path,
    ontology_path: Path,
    db_path: Path,
    report_path: Path,
    apply: bool,
) -> dict[str, Any]:
    import sqlite3

    correction_document = json.loads(correction_path.read_text(encoding="utf-8"))
    corrections: dict[str, str] = correction_document["corrections"]
    ontology_document = json.loads(ontology_path.read_text(encoding="utf-8"))
    ontology = ontology_document.get("ingredients", {})
    historical_before: dict[str, str | None] = {}
    if report_path.exists():
        previous_report = json.loads(report_path.read_text(encoding="utf-8"))
        if previous_report.get("applied"):
            historical_before = {item["ingredient"]: item.get("before") for item in previous_report.get("changes", [])}

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT i.name, COALESCE(io.category, i.group_name, '未分类') AS category
        FROM ingredients i
        LEFT JOIN ingredient_ontology io ON io.ingredient_id = i.id
        WHERE i.name IN ({})
        ORDER BY i.name
        """.format(",".join("?" for _ in corrections)),
        tuple(corrections),
    ).fetchall()
    database_before = {row["name"]: row["category"] for row in rows}

    changes = []
    missing_from_database = []
    missing_from_patch = []
    for name, category in sorted(corrections.items()):
        current_before = database_before.get(name)
        before = historical_before.get(name, current_before)
        if current_before is None:
            missing_from_database.append(name)
        if name not in ontology:
            missing_from_patch.append(name)
        changes.append({
            "ingredient": name,
            "before": before,
            "current_before": current_before,
            "after": category,
            "changed": before != category,
            "applied_now": current_before != category,
        })

    recipes_updated = 0
    ontology_entries_updated = 0
    if apply:
        backup_path = report_path.parent / "kitchen_before_food_taxonomy_review.sqlite"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        if not backup_path.exists():
            shutil.copy2(db_path, backup_path)

        for name, category in corrections.items():
            if name in ontology:
                ontology[name]["category"] = category
                ontology_entries_updated += 1
            conn.execute(
                """
                UPDATE ingredient_ontology
                SET category = ?
                WHERE ingredient_id = (SELECT id FROM ingredients WHERE name = ?)
                """,
                (category, name),
            )
            conn.execute("UPDATE ingredients SET group_name = ? WHERE name = ?", (category, name))

        for row in conn.execute("SELECT id, raw_json FROM recipes").fetchall():
            recipe = json.loads(row["raw_json"])
            recipe_ontology = recipe.get("ingredient_ontology", {})
            touched = False
            for name, category in corrections.items():
                if name in recipe_ontology and recipe_ontology[name].get("category") != category:
                    recipe_ontology[name]["category"] = category
                    touched = True
            if touched:
                conn.execute(
                    "UPDATE recipes SET raw_json = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (json.dumps(recipe, ensure_ascii=False), row["id"]),
                )
                recipes_updated += 1

        conn.commit()
        ontology_path.write_text(json.dumps(ontology_document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    conn.close()
    changed = [item for item in changes if item["changed"]]
    applied_now = [item for item in changes if item["applied_now"]]
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "applied": apply,
        "version": correction_document["version"],
        "taxonomy_basis": correction_document["taxonomy_basis"],
        "sources": correction_document["sources"],
        "summary": {
            "reviewed": len(corrections),
            "category_changes": len(changed),
            "changes_applied_now": len(applied_now),
            "already_correct": len(changes) - len(changed),
            "ontology_entries_updated": ontology_entries_updated,
            "recipes_updated": recipes_updated,
            "missing_from_database": len(missing_from_database),
            "missing_from_patch": len(missing_from_patch),
            "after_distribution": dict(sorted(Counter(corrections.values()).items())),
        },
        "missing_from_database": missing_from_database,
        "missing_from_patch": missing_from_patch,
        "changes": changes,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply reviewed ingredient category corrections.")
    parser.add_argument("--corrections", type=Path, default=DEFAULT_CORRECTIONS)
    parser.add_argument("--ontology", type=Path, default=DEFAULT_ONTOLOGY)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    report = apply_corrections(args.corrections, args.ontology, args.db, args.report, args.apply)
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
