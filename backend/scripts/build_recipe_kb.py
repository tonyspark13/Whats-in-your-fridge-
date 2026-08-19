from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.app.repository import connect, create_schema, import_recipe
from backend.app.services.normalization import normalize_ingredient_list


REQUIRED_FIELDS = {"name", "ingredients", "methods", "flow", "time_minutes", "difficulty", "flavor_profile"}


def validate_recipe(recipe: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    missing = sorted(REQUIRED_FIELDS - set(recipe))
    if missing:
        errors.append(f"missing fields: {', '.join(missing)}")
    ingredients = recipe.get("ingredients", {})
    if not ingredients.get("core"):
        errors.append("ingredients.core must contain at least one item")
    if not recipe.get("flow"):
        errors.append("flow must contain at least one node")
    return errors


def normalize_recipe(recipe: dict[str, Any]) -> dict[str, Any]:
    ingredients = recipe.setdefault("ingredients", {})
    for key in ("core", "important", "seasoning", "oil"):
        ingredients[key] = normalize_ingredient_list(ingredients.get(key, []))
    substitutable = ingredients.get("substitutable", {})
    ingredients["substitutable"] = {
        normalize_ingredient_list([ingredient])[0]: normalize_ingredient_list(substitutes)
        for ingredient, substitutes in substitutable.items()
        if normalize_ingredient_list([ingredient])
    }
    recipe.setdefault("source", {"type": "builder_import", "confidence": 0.7})
    return recipe


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    recipes: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        recipe = json.loads(line)
        errors = validate_recipe(recipe)
        if errors:
            raise ValueError(f"{path}:{line_number}: {'; '.join(errors)}")
        recipes.append(normalize_recipe(recipe))
    return recipes


def main() -> None:
    parser = argparse.ArgumentParser(description="Import normalized recipe JSONL into Kitchen DB.")
    parser.add_argument("input", type=Path, help="JSONL file containing one normalized recipe per line")
    parser.add_argument("--db", type=Path, default=ROOT / "backend" / "kitchen.db")
    args = parser.parse_args()

    recipes = load_jsonl(args.input)
    with connect(args.db) as conn:
        create_schema(conn)
        for recipe in recipes:
            import_recipe(conn, recipe)
    print(f"Imported {len(recipes)} recipes into {args.db}")


if __name__ == "__main__":
    main()
