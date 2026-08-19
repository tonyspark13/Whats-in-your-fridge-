from __future__ import annotations

from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.app.repository import connect, create_schema, search_ingredients
from backend.app.services.ingredient_normalizer import normalize_ingredient
from backend.app.services.ontology import classify_ingredient
from backend.app.services.recipe_import import merge_recipe_ontology, seed_ingredient_ontology
from backend.app.services.validation import validate_recipe


class KnowledgeBuilderTests(unittest.TestCase):
    def test_validation_allows_duplicate_ingredients_across_levels(self) -> None:
        result = validate_recipe(
            {
                "name": "重复测试菜",
                "ingredients": {
                    "core": ["鸡蛋"],
                    "important": ["鸡蛋"],
                    "seasoning": ["盐"],
                    "oil": ["食用油"],
                    "substitutable": {},
                },
                "methods": ["炒"],
                "actions": [{"name": "翻炒", "time_seconds": 120, "heat": "中火"}],
                "flow": ["备料", "翻炒", "出锅"],
                "time_minutes": 10,
                "difficulty": "easy",
                "flavor_profile": ["咸鲜"],
            }
        )
        self.assertTrue(result["valid"], result["errors"])

    def test_validation_rejects_duplicate_ingredients_within_level(self) -> None:
        result = validate_recipe(
            {
                "name": "同层重复测试菜",
                "ingredients": {
                    "core": ["鸡蛋", "鸡蛋"],
                    "important": [],
                    "seasoning": ["盐"],
                    "oil": ["食用油"],
                    "substitutable": {},
                },
                "methods": ["炒"],
                "actions": [{"name": "翻炒", "time_seconds": 120, "heat": "中火"}],
                "flow": ["备料", "翻炒", "出锅"],
                "time_minutes": 10,
                "difficulty": "easy",
                "flavor_profile": ["咸鲜"],
            }
        )
        self.assertFalse(result["valid"])
        self.assertTrue(any("ingredients.core" in error for error in result["errors"]))

    def test_validation_rejects_same_canonical_alias_within_level(self) -> None:
        recipe = {
            "name": "同层别名重复测试菜",
            "ingredients": {
                "core": ["鸡蛋", "蛋"],
                "important": [],
                "seasoning": ["盐"],
                "oil": ["食用油"],
                "substitutable": {},
            },
            "methods": ["炒"],
            "actions": [{"name": "翻炒", "time_seconds": 120, "heat": "中火"}],
            "flow": ["翻炒"],
            "time_minutes": 2,
            "difficulty": "easy",
            "flavor_profile": ["咸鲜"],
        }

        result = validate_recipe(recipe)

        self.assertFalse(result["valid"])
        self.assertTrue(any("鸡蛋" in error for error in result["errors"]))

    def test_correctly_distinguishes_semantic_ingredient_mappings(self) -> None:
        self.assertEqual(classify_ingredient("胡萝卜")["canonical"], "胡萝卜")
        self.assertEqual(classify_ingredient("萝卜")["canonical"], "萝卜")
        self.assertEqual(classify_ingredient("小米椒")["canonical"], "辣椒")
        self.assertEqual(classify_ingredient("干辣椒")["canonical"], "干辣椒")

    def test_validation_rejects_unstructured_actions(self) -> None:
        result = validate_recipe(
            {
                "name": "动作测试菜",
                "ingredients": {
                    "core": ["鸡蛋"],
                    "important": [],
                    "seasoning": ["盐"],
                    "oil": ["食用油"],
                    "substitutable": {},
                },
                "methods": ["炒"],
                "actions": [{"name": "翻炒"}],
                "flow": ["备料", "翻炒", "出锅"],
                "time_minutes": 10,
                "difficulty": "easy",
                "flavor_profile": ["咸鲜"],
            }
        )
        self.assertFalse(result["valid"])
        self.assertTrue(any("time_seconds" in error for error in result["errors"]))

    def test_ingredient_search_matches_alias(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db") as handle:
            conn = connect(Path(handle.name))
            try:
                create_schema(conn)
                seed_ingredient_ontology(conn)
                results = search_ingredients(conn, "西红柿")
            finally:
                conn.close()
        self.assertTrue(results)
        self.assertEqual(results[0]["name"], "番茄")
        self.assertIn("酸甜", results[0]["flavor_profile"])

    def test_ingredient_normalizer_returns_canonical_subtype_and_category(self) -> None:
        normalized = normalize_ingredient("猪里脊肉")
        self.assertEqual(normalized.canonical, "猪肉")
        self.assertEqual(normalized.subtype, "里脊")
        self.assertEqual(normalized.category, "肉类")

    def test_ontology_classifies_aliases(self) -> None:
        tofu = classify_ingredient("嫩豆腐")
        self.assertIsNotNone(tofu)
        self.assertEqual(tofu["canonical"], "豆腐")
        self.assertEqual(tofu["category"], "蛋奶豆制品")

    def test_ontology_merge_updates_existing_without_duplicates(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db") as handle:
            conn = connect(Path(handle.name))
            try:
                create_schema(conn)
                seed_ingredient_ontology(conn)
                merge_recipe_ontology(
                    conn,
                    {
                        "ingredients": {
                            "core": ["番茄"],
                            "important": [],
                            "seasoning": [],
                            "oil": [],
                            "substitutable": {"番茄": ["小番茄"]},
                        },
                        "ingredient_ontology": {
                            "番茄": {
                                "category": "蔬菜",
                                "aliases": ["西红柿", "小番茄"],
                                "substitutes": ["罐头番茄"],
                                "flavor_profile": ["酸甜", "果香"],
                            }
                        },
                    },
                )
                results = search_ingredients(conn, "番茄")
            finally:
                conn.close()
        tomato = next(item for item in results if item["name"] == "番茄")
        self.assertEqual(tomato["aliases"].count("西红柿"), 1)
        self.assertIn("小番茄", tomato["aliases"])
        self.assertIn("罐头番茄", tomato["substitutes"])
        self.assertIn("果香", tomato["flavor_profile"])

    def test_validation_normalizes_time_heat_and_flow(self) -> None:
        result = validate_recipe(
            {
                "name": "归一化测试菜",
                "ingredients": {
                    "core": ["嫩豆腐"],
                    "important": [],
                    "seasoning": ["白糖"],
                    "oil": ["食用油"],
                    "substitutable": {},
                },
                "methods": ["拌"],
                "actions": [
                    {"name": "备料", "time_seconds": 60, "heat": "无火"},
                    {"name": "调味", "time_seconds": 120, "heat": "中小火"},
                ],
                "flow": ["先把豆腐切块，再调味拌匀"],
                "time_minutes": 20,
                "difficulty": "easy",
                "flavor_profile": ["清淡"],
            }
        )
        self.assertTrue(result["valid"])
        self.assertEqual(result["recipe"]["time_minutes"], 3)
        self.assertEqual([action["heat"] for action in result["recipe"]["actions"]], ["none", "medium_low"])
        self.assertEqual(result["recipe"]["flow"], ["备料", "调味"])

    def test_recipe_seed_20_is_name_list(self) -> None:
        seed_path = ROOT / "data" / "recipe_seed_20.json"
        import json

        names = json.loads(seed_path.read_text(encoding="utf-8"))
        self.assertEqual(len(names), 20)
        self.assertTrue(all(isinstance(name, str) and name for name in names))


if __name__ == "__main__":
    unittest.main()
