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

from backend.app.repository import connect
from backend.app.services.normalization import normalize_ingredient_name
from backend.app.services.ontology import classify_ingredient
from backend.app.services.validation import validate_recipe


LEVELS = ("core", "important", "seasoning", "oil")
SEMANTIC_DUPLICATE_CANDIDATES = [
    {
        "names": ["番茄炒蛋", "番茄炒鸡蛋"],
        "reason": "同一道家常菜的常见异名，目前保留为独立记录以避免未经确认的数据删除。",
    }
]


def audit_database(db_path: Path) -> dict[str, Any]:
    with connect(db_path) as conn:
        rows = conn.execute("SELECT raw_json FROM recipes ORDER BY name").fetchall()
    recipes = [json.loads(row["raw_json"]) for row in rows]

    ingredient_total = 0
    ingredient_matched = 0
    unmatched: Counter[str] = Counter()
    cross_level_duplicates: list[dict[str, str]] = []
    method_counts: Counter[str] = Counter()
    invalid: list[dict[str, Any]] = []
    tiers: Counter[str] = Counter()
    confidence_bands: Counter[str] = Counter()
    reference_links: set[str] = set()
    source_record_ids: set[str] = set()

    for recipe in recipes:
        result = validate_recipe(recipe)
        if not result["valid"]:
            invalid.append({"name": recipe.get("name"), "errors": result["errors"]})

        seen: dict[str, str] = {}
        for level in LEVELS:
            for ingredient in recipe.get("ingredients", {}).get(level, []):
                ingredient_total += 1
                match = classify_ingredient(normalize_ingredient_name(ingredient))
                if match:
                    ingredient_matched += 1
                    canonical = match["canonical"]
                else:
                    unmatched[ingredient] += 1
                    canonical = normalize_ingredient_name(ingredient)
                if level != "oil" and canonical in seen:
                    cross_level_duplicates.append(
                        {
                            "recipe": recipe["name"],
                            "canonical": canonical,
                            "first_level": seen[canonical],
                            "duplicate_level": level,
                        }
                    )
                if level != "oil":
                    seen[canonical] = level

        method_counts.update(recipe.get("methods", []))
        quality = recipe.get("quality", {})
        confidence = quality.get("confidence")
        if confidence is None:
            confidence_bands["unassessed"] += 1
        elif confidence >= 0.85:
            confidence_bands["high_0.85_plus"] += 1
        elif confidence >= 0.70:
            confidence_bands["medium_0.70_to_0.849"] += 1
        else:
            confidence_bands["limited_below_0.70"] += 1
        tiers[quality.get("maintenance", {}).get("evidence_tier", "unclassified")] += 1
        reference_links.update(recipe.get("source", {}).get("references", []))
        source_record_ids.update(
            str(item) for item in recipe.get("source", {}).get("source_record_ids", []) if item
        )

    total_steps = sum(method_counts.values())
    repeated_occurrences = sum(count for count in method_counts.values() if count > 1)
    duplicate_excess = total_steps - len(method_counts)
    confidences = [recipe.get("quality", {}).get("confidence") for recipe in recipes]
    assessed_confidences = [value for value in confidences if isinstance(value, (int, float))]

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "database": str(db_path),
        "scope": {
            "total_recipes": len(recipes),
            "maintained_recipes": sum(
                recipe.get("source", {}).get("type") == "web_research_maintained"
                for recipe in recipes
            ),
            "verified_recipes": sum(bool(recipe.get("quality", {}).get("verified")) for recipe in recipes),
            "validation_passed": len(recipes) - len(invalid),
            "validation_failed": len(invalid),
        },
        "confidence": {
            "average": round(sum(assessed_confidences) / len(assessed_confidences), 4) if assessed_confidences else None,
            "bands": dict(confidence_bands),
            "evidence_tiers": dict(tiers),
        },
        "evidence": {
            "unique_source_record_ids": len(source_record_ids),
            "unique_reference_urls": len(reference_links),
            "reference_urls": sorted(reference_links),
        },
        "ingredients": {
            "total_links": ingredient_total,
            "matched_links": ingredient_matched,
            "coverage_percentage": round(ingredient_matched / ingredient_total * 100, 2) if ingredient_total else 0,
            "unmatched": [{"ingredient": name, "recipes": count} for name, count in unmatched.most_common()],
            "cross_level_duplicates": cross_level_duplicates,
        },
        "methods": {
            "total_steps": total_steps,
            "unique_steps": len(method_counts),
            "repeated_occurrence_ratio": round(repeated_occurrences / total_steps, 4) if total_steps else 0,
            "duplicate_excess_ratio": round(duplicate_excess / total_steps, 4) if total_steps else 0,
            "top_repeated_steps": [
                {"step": step, "recipes": count}
                for step, count in method_counts.most_common(20)
                if count > 1
            ],
        },
        "semantic_duplicate_candidates": [
            candidate
            for candidate in SEMANTIC_DUPLICATE_CANDIDATES
            if all(name in {recipe.get("name") for recipe in recipes} for name in candidate["names"])
        ],
        "validation_errors": invalid,
        "quality_note": "Confidence measures source coverage and internal consistency. verified=false means the recipe is not claimed as an official culinary standard.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit recipe reliability and traceability in SQLite.")
    parser.add_argument("--db", type=Path, default=ROOT / "backend" / "kitchen.db")
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "backend" / "reports" / "recipe_research_maintenance_summary.json",
    )
    args = parser.parse_args()
    report = audit_database(args.db)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
