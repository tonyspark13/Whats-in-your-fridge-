from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.app.services.scoring import generate_meal_combinations, recommend_recipes, score_recipe
from backend.app.services.seafood import seafood_timer


RECIPES = json.loads((ROOT / "data" / "recipes.seed.json").read_text(encoding="utf-8"))["recipes"]


class ScoringTests(unittest.TestCase):
    def test_tomato_egg_is_top_match(self) -> None:
        ranked = recommend_recipes(RECIPES, ["鸡蛋", "番茄", "豆腐", "青椒", "猪肉"])
        self.assertEqual(ranked[0]["recipe"]["name"], "番茄炒鸡蛋")
        self.assertGreaterEqual(ranked[0]["match"]["score"], 90)

    def test_substitute_counts_as_match(self) -> None:
        recipe = next(item for item in RECIPES if item["name"] == "肉末蒸蛋")
        match = score_recipe(recipe, ["鸡蛋", "猪肉"])
        self.assertTrue(match["has_all_core"])

    def test_recommendations_exclude_recipes_without_ingredient_matches(self) -> None:
        recipes = [
            {"name": "苹果薄饼", "ingredients": {"core": ["苹果"], "important": []}, "time_minutes": 15},
            {"name": "白灼生菜", "ingredients": {"core": ["生菜"], "important": []}, "time_minutes": 12},
        ]

        ranked = recommend_recipes(recipes, ["苹果"])

        self.assertEqual([item["recipe"]["name"] for item in ranked], ["苹果薄饼"])

    def test_meal_combination_returns_named_plan(self) -> None:
        combos = generate_meal_combinations(RECIPES, ["鸡蛋", "番茄", "豆腐", "青椒", "猪肉"])
        self.assertTrue(combos)
        self.assertIn("recipes", combos[0])

    def test_seafood_timer_yellow_croaker_steam(self) -> None:
        result = seafood_timer("黄鱼", 600, "蒸")
        self.assertEqual(result["suggested_minutes"], [12, 14])


if __name__ == "__main__":
    unittest.main()
