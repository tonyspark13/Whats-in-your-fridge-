from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.app.repository import connect, create_schema, import_recipe
from backend.app.services.validation import validate_recipe


def recipe_payload(**overrides: object) -> dict[str, object]:
    recipe: dict[str, object] = {
        "name": "schema freeze recipe",
        "ingredients": {
            "core": ["番茄"],
            "important": [],
            "seasoning": ["盐"],
            "oil": ["食用油"],
            "substitutable": {},
        },
        "methods": ["炒"],
        "actions": [{"name": "炒制", "time_seconds": 60, "heat": "none"}],
        "flow": ["炒制"],
        "time_minutes": 1,
        "difficulty": "easy",
        "flavor_profile": ["咸鲜"],
    }
    recipe.update(overrides)
    return recipe


class RecipeSchemaFreezeTests(unittest.TestCase):
    def test_backward_schema(self) -> None:
        recipe = recipe_payload(source={"type": "manual_seed", "confidence": 1.0})

        result = validate_recipe(recipe)

        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual(result["recipe"]["source"]["type"], "manual_seed")
        self.assertEqual(result["recipe"]["source"]["confidence"], 1.0)

    def test_new_metadata_fields(self) -> None:
        recipe = recipe_payload(
            source={"type": "local_dataset", "origin": "data/raw_recipes.json", "version": "2026-08-18"},
            quality={"verified": True, "confidence": 0.94},
        )

        result = validate_recipe(recipe)

        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual(result["recipe"]["source"]["origin"], "data/raw_recipes.json")
        self.assertEqual(result["recipe"]["source"]["version"], "2026-08-18")
        self.assertTrue(result["recipe"]["quality"]["verified"])
        self.assertEqual(result["recipe"]["quality"]["confidence"], 0.94)

    def test_import_without_source(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db") as handle:
            with connect(Path(handle.name)) as conn:
                create_schema(conn)
                import_recipe(conn, recipe_payload())
                row = conn.execute("SELECT source_type, source_confidence, raw_json FROM recipes").fetchone()

        self.assertEqual(row["source_type"], "unknown")
        self.assertEqual(row["source_confidence"], 0)
        self.assertNotIn("source", json.loads(row["raw_json"]))

    def test_import_with_source(self) -> None:
        recipe = recipe_payload(
            source={"type": "local_dataset", "origin": "data/raw_recipes.json", "version": "2026-08-18"},
            quality={"verified": True, "confidence": 0.88},
        )

        with tempfile.NamedTemporaryFile(suffix=".db") as handle:
            with connect(Path(handle.name)) as conn:
                create_schema(conn)
                import_recipe(conn, recipe)
                row = conn.execute("SELECT source_type, source_confidence, raw_json FROM recipes").fetchone()

        stored = json.loads(row["raw_json"])
        self.assertEqual(row["source_type"], "local_dataset")
        self.assertEqual(row["source_confidence"], 0.88)
        self.assertEqual(stored["source"]["origin"], "data/raw_recipes.json")
        self.assertTrue(stored["quality"]["verified"])


if __name__ == "__main__":
    unittest.main()
