from __future__ import annotations

from collections import Counter
import unittest

from backend.app.services.recipe_reliability import assess_recipe_reliability


def recipe(name: str, action: str) -> dict:
    return {
        "name": name,
        "aliases": [],
        "cuisine": ["家常菜"],
        "category": ["炒菜"],
        "ingredients": {
            "core": [{"name": "鸡蛋", "canonical": "egg"}],
            "important": [],
            "seasoning": ["盐"],
            "oil": ["食用油"],
        },
        "methods": [{"step": 1, "action": action}],
        "difficulty": "easy",
        "time_minutes": 10,
        "tags": ["家常"],
    }


class RecipeReliabilityTests(unittest.TestCase):
    def test_unique_method_scores_above_repeated_template(self) -> None:
        frequencies = Counter({"独有切配后翻炒": 1, "通用翻炒模板": 100})

        unique = assess_recipe_reliability(recipe("独有菜", "独有切配后翻炒"), frequencies)
        repeated = assess_recipe_reliability(recipe("模板菜", "通用翻炒模板"), frequencies)

        self.assertGreater(unique["confidence"], repeated["confidence"])

    def test_validation_error_reduces_confidence(self) -> None:
        raw = recipe("冲突菜", "切配后翻炒")
        frequencies = Counter({"切配后翻炒": 1})

        valid = assess_recipe_reliability(raw, frequencies)
        invalid = assess_recipe_reliability(raw, frequencies, ["duplicate ingredient"])

        self.assertEqual(valid["dimensions"]["internal_consistency"], 1.0)
        self.assertEqual(invalid["dimensions"]["internal_consistency"], 0.0)
        self.assertGreater(valid["confidence"], invalid["confidence"])

    def test_official_recipe_evidence_increases_provenance_dimension(self) -> None:
        frequencies = Counter({"豆腐烧制后勾芡": 1})

        assessed = assess_recipe_reliability(recipe("麻婆豆腐", "豆腐烧制后勾芡"), frequencies)

        self.assertEqual(assessed["dimensions"]["external_provenance"], 0.85)
        self.assertTrue(assessed["external_evidence"]["sources"])


if __name__ == "__main__":
    unittest.main()
