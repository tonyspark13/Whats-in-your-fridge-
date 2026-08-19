from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.app.repository import connect, create_schema, import_recipe
from backend.app.services.local_recipe_import import load_raw_recipes, normalize_local_recipe
from backend.app.services.recipe_import import merge_recipe_ontology, seed_ingredient_ontology
from backend.app.services.recipe_reliability import (
    RELIABILITY_MODEL_VERSION,
    RELIABILITY_WEIGHTS,
    RESEARCH_REFERENCES,
    assess_recipe_reliability,
    method_frequencies,
)
from backend.app.services.validation import validate_recipe


def enrich_database(source_file: Path, db_path: Path, report_path: Path) -> dict[str, Any]:
    raw_recipes = load_raw_recipes(source_file)
    frequencies = method_frequencies(raw_recipes)
    assessments: list[dict[str, Any]] = []
    imported: list[str] = []
    failed: list[dict[str, Any]] = []

    with connect(db_path) as conn:
        create_schema(conn)
        seed_ingredient_ontology(conn)
        for raw_recipe in raw_recipes:
            normalized, normalization_warnings = normalize_local_recipe(raw_recipe, source_file=source_file)
            validation = validate_recipe(normalized)
            assessment = assess_recipe_reliability(raw_recipe, frequencies, validation["errors"])
            assessment["normalization_warnings"] = normalization_warnings + validation["warnings"]
            assessments.append(assessment)
            if not validation["valid"]:
                failed.append({"name": raw_recipe.get("name"), "errors": validation["errors"]})
                continue

            recipe = validation["recipe"]
            recipe["source"] = {
                "type": "research_assessed_local_dataset",
                "origin": str(source_file),
                "version": RELIABILITY_MODEL_VERSION,
            }
            recipe["quality"] = {
                "verified": assessment["verified"],
                "confidence": assessment["confidence"],
            }
            merge_recipe_ontology(conn, recipe)
            import_recipe(conn, recipe)
            imported.append(recipe["name"])

        stored = conn.execute(
            "SELECT COUNT(*) AS count, MIN(source_confidence) AS minimum, MAX(source_confidence) AS maximum, AVG(source_confidence) AS average FROM recipes WHERE source_type = ?",
            ("research_assessed_local_dataset",),
        ).fetchone()

    grades = Counter(item["grade"] for item in assessments)
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_file": str(source_file),
        "database": str(db_path),
        "model_version": RELIABILITY_MODEL_VERSION,
        "weights": RELIABILITY_WEIGHTS,
        "research_references": RESEARCH_REFERENCES,
        "total_recipes": len(raw_recipes),
        "imported": len(imported),
        "failed": len(failed),
        "failed_records": failed,
        "grade_distribution": dict(sorted(grades.items())),
        "stored_confidence": {
            "count": stored["count"],
            "minimum": round(stored["minimum"], 4) if stored["minimum"] is not None else None,
            "maximum": round(stored["maximum"], 4) if stored["maximum"] is not None else None,
            "average": round(stored["average"], 4) if stored["average"] is not None else None,
        },
        "assessments": assessments,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Assess recipe reliability and persist valid recipes to SQLite.")
    parser.add_argument("--file", type=Path, default=ROOT / "backend" / "recipes_200_production_cleaned.json")
    parser.add_argument("--db", type=Path, default=ROOT / "backend" / "kitchen.db")
    parser.add_argument("--report", type=Path, default=ROOT / "backend" / "reports" / "recipe_reliability_report.json")
    args = parser.parse_args()

    report = enrich_database(args.file, args.db, args.report)
    print(json.dumps({key: report[key] for key in ("total_recipes", "imported", "failed", "grade_distribution", "stored_confidence")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
