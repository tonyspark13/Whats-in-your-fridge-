from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.repository import connect, create_schema
from backend.app.services.local_recipe_import import import_local_recipes, load_raw_recipes


def ontology_coverage_report(report: dict) -> dict:
    coverage = report.get("all_input_ontology_coverage", report["ontology_coverage"])
    return {
        "source_file": report["source_file"],
        "timestamp": report["timestamp"],
        "total_recipes": report["total_recipes"],
        "success": report["success"],
        "failed": report["failed"],
        "ontology_coverage": coverage,
        "imported_recipe_ontology_coverage": report["ontology_coverage"],
        "missing_ingredient_count": len(coverage.get("unmapped_ingredients", [])),
        "missing_ingredients": coverage.get("unmapped_ingredients", []),
    }


def missing_ingredient_candidates(report: dict) -> dict:
    if "missing_ingredient_candidates" in report:
        return {
            "source_file": report["source_file"],
            "timestamp": report["timestamp"],
            "candidates": report["missing_ingredient_candidates"],
        }
    counts: dict[str, int] = {}
    for item in report.get("imported", []):
        ingredients = item.get("recipe", {}).get("ingredients", {})
        for level in ("core", "important", "seasoning", "oil"):
            for ingredient in ingredients.get(level, []):
                if ingredient in report["ontology_coverage"].get("unmapped_ingredients", []):
                    counts[ingredient] = counts.get(ingredient, 0) + 1
    return {
        "source_file": report["source_file"],
        "timestamp": report["timestamp"],
        "candidates": [
            {"name": name, "count": count}
            for name, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Import local recipe JSON into the offline recipe database.")
    parser.add_argument("--file", type=Path, required=True, help="JSON file containing local recipes")
    parser.add_argument("--db", type=Path, default=ROOT / "backend" / "kitchen.db")
    parser.add_argument("--report", type=Path, default=ROOT / "data" / "local_recipe_import_report.json")
    parser.add_argument("--ontology-report", type=Path, default=None)
    parser.add_argument("--missing-candidates", type=Path, default=None)
    parser.add_argument("--dry-run", action="store_true", help="Normalize and validate without writing to SQLite")
    parser.add_argument("--strict-exit", action="store_true", help="Exit with status 1 when any recipe fails")
    args = parser.parse_args()

    raw_recipes = load_raw_recipes(args.file)
    with connect(args.db) as conn:
        create_schema(conn)
        report = import_local_recipes(conn, raw_recipes, source_file=args.file, dry_run=args.dry_run)

    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    ontology_report_path = args.ontology_report or args.report.with_name("ontology_coverage_report.json")
    missing_candidates_path = args.missing_candidates or args.report.with_name("missing_ingredient_candidates.json")
    ontology_report_path.parent.mkdir(parents=True, exist_ok=True)
    missing_candidates_path.parent.mkdir(parents=True, exist_ok=True)
    ontology_report_path.write_text(json.dumps(ontology_coverage_report(report), ensure_ascii=False, indent=2), encoding="utf-8")
    missing_candidates_path.write_text(json.dumps(missing_ingredient_candidates(report), ensure_ascii=False, indent=2), encoding="utf-8")

    print("Local recipe import complete")
    print(f"Total recipes: {report['total_recipes']}")
    print(f"Success: {report['success']}")
    print(f"Failed: {report['failed']}")
    print(f"Ingredient coverage: {report['ingredient_coverage']['rate']}")
    print(f"Ontology coverage: {report['ontology_coverage']['rate']}")
    print(f"Canonical ingredient coverage: {report['canonical_ingredient_coverage']['rate']}")
    print(f"Validation warnings: {len(report['validation_warnings'])}")
    print(f"Import report written to {args.report}")
    print(f"Ontology coverage report written to {ontology_report_path}")
    print(f"Missing ingredient candidates written to {missing_candidates_path}")

    if args.strict_exit and report["failed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
