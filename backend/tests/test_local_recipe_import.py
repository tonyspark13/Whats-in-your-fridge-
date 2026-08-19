from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.app.repository import connect, create_schema, list_recipes
from backend.app.services.local_recipe_import import import_local_recipes, load_raw_recipes, normalize_local_recipe
from scripts.import_local_recipes import main


def sample_recipe(name: str, core: list[str] | None = None) -> dict[str, object]:
    return {
        "name": name,
        "cuisines": ["家常菜"],
        "categories": ["测试"],
        "ingredients": {
            "core": core or ["西红柿", "鸡蛋"],
            "important": ["生姜"],
            "seasoning": ["盐"],
            "oil": ["食用油"],
            "substitutable": {"生姜": ["大蒜"]},
        },
        "methods": ["炒"],
        "actions": [
            {"name": "备料", "time_seconds": 60, "heat": "离火"},
            {"name": "烹调", "time_seconds": 120, "heat": "中火"},
        ],
        "flow": ["备料", "烹调"],
        "time_minutes": 3,
        "difficulty": "easy",
        "flavor_profile": ["咸鲜"],
    }


def ten_sample_recipes() -> list[dict[str, object]]:
    cores = [
        ["西红柿", "鸡蛋"],
        ["排骨"],
        ["嫩豆腐"],
        ["小青椒", "猪里脊肉"],
        ["鸡胸"],
        ["黄鱼"],
        ["虾"],
        ["土豆"],
        ["菠菜"],
        ["牛肉卷"],
    ]
    return [sample_recipe(f"本地测试菜{index}", core) for index, core in enumerate(cores, start=1)]


class LocalRecipeImportTests(unittest.TestCase):
    def test_imports_ten_sample_recipes_without_llm_call(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db") as handle:
            with connect(Path(handle.name)) as conn:
                create_schema(conn)
                report = import_local_recipes(conn, ten_sample_recipes())
                recipes = list_recipes(conn)

        self.assertEqual(report["total_recipes"], 10)
        self.assertEqual(report["success"], 10)
        self.assertEqual(report["failed"], 0)
        self.assertEqual(len(recipes), 10)
        self.assertGreaterEqual(report["ingredient_coverage"]["rate"], 1.0)
        self.assertGreater(report["ontology_coverage"]["rate"], 0.8)

    def test_duplicate_detection_skips_duplicate_recipe_names(self) -> None:
        recipes = [sample_recipe("重复测试菜"), sample_recipe("重复测试菜")]
        with tempfile.NamedTemporaryFile(suffix=".db") as handle:
            with connect(Path(handle.name)) as conn:
                create_schema(conn)
                report = import_local_recipes(conn, recipes)
                stored = list_recipes(conn)

        self.assertEqual(report["success"], 1)
        self.assertEqual(report["failed"], 1)
        self.assertEqual(report["duplicate_recipes"], ["重复测试菜"])
        self.assertEqual(len(stored), 1)

    def test_ingredient_normalization_uses_canonical_names(self) -> None:
        recipe, warnings = normalize_local_recipe(sample_recipe("归一化测试菜", ["西红柿", "猪里脊肉"]))

        self.assertEqual(warnings, [])
        self.assertEqual(recipe["ingredients"]["core"], ["番茄", "猪肉"])
        self.assertEqual(recipe["ingredients"]["important"], ["姜"])
        self.assertEqual(recipe["ingredients"]["substitutable"], {"姜": ["蒜"]})

    def test_methods_step_objects_become_actions(self) -> None:
        recipe, warnings = normalize_local_recipe(
            {
                "name": "步骤对象测试菜",
                "cuisine": ["家常菜"],
                "category": ["测试"],
                "ingredients": {
                    "core": [{"name": "鸡蛋", "canonical": "egg"}],
                    "important": [],
                    "seasoning": ["盐"],
                    "oil": ["食用油"],
                },
                "methods": [
                    {"step": 1, "action": "鸡蛋打散", "duration_minutes": 2},
                    {"step": 2, "action": "中火炒熟", "heat": "中火", "duration_minutes": 3},
                ],
                "difficulty": "easy",
                "time_minutes": 5,
                "tags": ["家常"],
            }
        )

        self.assertEqual(warnings, ["derived flow from actions"])
        self.assertEqual(recipe["actions"][0]["name"], "鸡蛋打散")
        self.assertEqual(recipe["actions"][0]["time_seconds"], 120)
        self.assertEqual(recipe["actions"][1]["heat"], "中火")
        self.assertEqual(recipe["flow"], ["鸡蛋打散", "中火炒熟"])
        self.assertEqual(recipe["methods"], ["鸡蛋打散", "中火炒熟"])

    def test_import_rejects_same_canonical_ingredient_within_level(self) -> None:
        raw = sample_recipe("同层别名重复导入", ["鸡蛋", "蛋"])
        with tempfile.NamedTemporaryFile(suffix=".db") as handle:
            with connect(Path(handle.name)) as conn:
                create_schema(conn)
                report = import_local_recipes(conn, [raw], dry_run=True)

        self.assertEqual(report["success"], 0)
        self.assertEqual(report["failed"], 1)
        self.assertTrue(any("ingredients.core" in error for error in report["failed_records"][0]["validation"]["errors"]))

    def test_sqlite_insertion_populates_recipe_and_ingredients(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db") as handle:
            with connect(Path(handle.name)) as conn:
                create_schema(conn)
                import_local_recipes(conn, [sample_recipe("入库测试菜")])
                recipe_count = conn.execute("SELECT COUNT(*) AS count FROM recipes").fetchone()["count"]
                ingredient_count = conn.execute("SELECT COUNT(*) AS count FROM recipe_ingredients").fetchone()["count"]

        self.assertEqual(recipe_count, 1)
        self.assertEqual(ingredient_count, 5)

    def test_cli_loads_file_and_writes_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            input_path = tmp / "raw_recipes.json"
            db_path = tmp / "kitchen.db"
            report_path = tmp / "report.json"
            input_path.write_text(json.dumps({"recipes": ten_sample_recipes()}, ensure_ascii=False), encoding="utf-8")

            argv = [
                "import_local_recipes.py",
                "--file",
                str(input_path),
                "--db",
                str(db_path),
                "--report",
                str(report_path),
            ]
            with patch.object(sys, "argv", argv):
                main()

            report = json.loads(report_path.read_text(encoding="utf-8"))

        self.assertEqual(report["total_recipes"], 10)
        self.assertEqual(report["success"], 10)

    def test_load_rejects_more_than_500_recipes(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            input_path = Path(tmpdir) / "raw_recipes.json"
            input_path.write_text(json.dumps([sample_recipe(f"菜{index}") for index in range(501)], ensure_ascii=False), encoding="utf-8")

            with self.assertRaises(ValueError):
                load_raw_recipes(input_path)


if __name__ == "__main__":
    unittest.main()
