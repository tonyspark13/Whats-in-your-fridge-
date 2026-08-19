from __future__ import annotations

import json
from pathlib import Path
import re
import unittest

from backend.scripts.import_world_recipes import (
    _ingredient_name,
    canonical_ingredient,
    ingredient_conversion_issues,
    ingredient_info,
    translate_visible_ingredient,
    translate_visible_method,
    title_key,
)


class WorldRecipeImportTests(unittest.TestCase):
    def test_measurements_are_removed_from_ingredient_name(self) -> None:
        self.assertEqual(_ingredient_name("2 tablespoons of garlic, minced"), "garlic")
        self.assertEqual(canonical_ingredient("1/2 kilo of all-purpose flour"), "面粉")

    def test_equipment_is_not_imported_as_an_ingredient(self) -> None:
        self.assertEqual(_ingredient_name("Two glass marbles"), "")

    def test_half_and_half_is_preserved_as_a_food_name(self) -> None:
        self.assertEqual(canonical_ingredient("1 cup half and half"), "淡奶油")

    def test_translated_water_is_classified_as_seasoning(self) -> None:
        self.assertEqual(ingredient_info("清水")["category"], "调味")

    def test_title_key_normalizes_diacritics_and_punctuation(self) -> None:
        self.assertEqual(title_key("Tiramisù"), "tiramisu")

    def test_unicode_homoglyph_and_preparation_qualifiers_are_normalized(self) -> None:
        self.assertEqual(canonical_ingredient("Сrab meat (300 grams)"), "蟹肉")
        self.assertEqual(canonical_ingredient("8 bone-in, skin-on chicken thighs"), "鸡腿肉")

    def test_serving_and_package_artifacts_are_normalized(self) -> None:
        self.assertEqual(canonical_ingredient("2 pcs salmon fillet"), "三文鱼")
        self.assertEqual(canonical_ingredient("1-2 potatoes per serving"), "土豆")

    def test_slash_separated_masala_alternative_is_one_seasoning(self) -> None:
        self.assertEqual(canonical_ingredient("Garam Masala/Chicken Masala 1 tbsp"), "印度综合香料")
        self.assertEqual(ingredient_info("印度综合香料")["category"], "香料")

    def test_reviewed_world_ingredients_use_food_taxonomy_categories(self) -> None:
        expected = {
            "意大利细面": "主食",
            "意式面包糠": "主食",
            "安杜伊香肠": "肉类",
            "意式培根": "肉类",
            "佩科里诺奶酪": "蛋奶豆制品",
            "挪威鲭鱼片": "水产",
            "口蘑": "菌菇",
            "葱姜蒜": "芳香基础",
            "醋": "液体调味",
        }
        self.assertEqual({name: ingredient_info(name)["category"] for name in expected}, expected)

    def test_conversion_quality_scan_flags_truncated_names(self) -> None:
        recipe = {"ingredients": {"core": ["Rab Meat"], "important": [], "seasoning": [], "oil": []}}
        self.assertEqual(len(ingredient_conversion_issues(recipe)), 1)

    def test_visible_translation_helpers_preserve_titles_but_translate_content(self) -> None:
        translations = {
            "ingredients": {"Cucumber": {"zh": "黄瓜"}},
            "methods": {"Wash the cucumber.": "将黄瓜洗净。"},
        }
        self.assertEqual(translate_visible_ingredient("Cucumber", translations), "黄瓜")
        self.assertEqual(translate_visible_method("Wash the cucumber.", translations), "将黄瓜洗净。")
        self.assertEqual(translate_visible_ingredient("番茄", translations), "番茄")

    def test_checked_in_world_translation_map_is_complete_and_chinese_only(self) -> None:
        path = Path(__file__).resolve().parents[1] / "data" / "world_recipe_zh_translation.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(len(data["ingredients"]), 337)
        self.assertEqual(len(data["methods"]), 858)
        translated_values = [entry["zh"] for entry in data["ingredients"].values()]
        translated_values.extend(data["methods"].values())
        self.assertFalse([value for value in translated_values if re.search(r"[A-Za-z]", value)])


if __name__ == "__main__":
    unittest.main()
