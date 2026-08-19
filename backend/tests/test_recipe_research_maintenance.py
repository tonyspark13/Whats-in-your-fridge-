from __future__ import annotations

import unittest

from backend.scripts.maintain_limited_recipes import (
    _build_flow,
    _canonical_key,
    _maintain_recipe,
)


def recipe_fixture(name: str, core: list[str]) -> dict:
    return {
        "name": name,
        "ingredients": {
            "core": core,
            "important": ["姜", "葱"],
            "seasoning": ["盐", "生抽", "料酒"],
            "oil": ["食用油"],
            "substitutable": {},
        },
        "methods": ["通用步骤一", "通用步骤二", "通用步骤三"],
        "actions": [
            {"name": "通用步骤一", "time_seconds": 60, "heat": "none"},
            {"name": "通用步骤二", "time_seconds": 60, "heat": "high"},
            {"name": "通用步骤三", "time_seconds": 60, "heat": "high"},
        ],
        "flow": ["通用步骤一", "通用步骤二", "通用步骤三"],
        "time_minutes": 20,
        "difficulty": "medium",
        "flavor_profile": [],
        "cuisines": ["家常菜"],
        "categories": ["家常菜"],
        "source": {"type": "test"},
        "quality": {"verified": False, "confidence": 0.625},
    }


class RecipeResearchMaintenanceTests(unittest.TestCase):
    def test_three_cup_chicken_uses_signature_ingredients_and_finishes_with_basil(self) -> None:
        recipe = recipe_fixture("三杯鸡", ["鸡腿肉"])
        maintained, added = _maintain_recipe(
            recipe,
            ["九层塔", "蒜", "米酒", "糖", "芝麻油"],
            [{"did": "source-1"}],
            "2026-08-19T00:00:00+00:00",
        )

        self.assertEqual(maintained["ingredients"]["oil"], ["芝麻油"])
        self.assertIn("米酒", maintained["ingredients"]["seasoning"])
        self.assertNotIn("料酒", maintained["ingredients"]["seasoning"])
        self.assertIn("九层塔", maintained["ingredients"]["important"])
        self.assertIn("九层塔", maintained["methods"][-1])
        self.assertNotIn("九层塔", maintained["methods"][1])
        self.assertIn("芝麻油", added["oil"])

    def test_aliases_share_one_canonical_identity(self) -> None:
        self.assertEqual(_canonical_key("虾仁"), _canonical_key("大虾"))
        self.assertEqual(_canonical_key("鱼片"), _canonical_key("草鱼片"))

    def test_fried_rice_noodle_flow_prepares_egg_separately(self) -> None:
        recipe = recipe_fixture("鸡蛋炒米粉", ["鸡蛋", "米粉"])
        flow = _build_flow(recipe)

        self.assertEqual(len(flow), 6)
        self.assertIn("鸡蛋打散", flow[1])
        self.assertIn("蛋液炒至刚凝固", flow[2])
        self.assertTrue(all("肉类提前腌制" not in step for step in flow))

    def test_fried_rice_flow_names_its_specific_ingredients(self) -> None:
        recipe = recipe_fixture("腊肠炒饭", ["米饭", "鸡蛋", "腊肠"])
        flow = _build_flow(recipe)

        self.assertEqual(len(flow), 6)
        self.assertTrue(any("腊肠" in step for step in flow))
        self.assertTrue(any("颗粒分明" in step for step in flow))

    def test_black_pepper_pasta_flow_is_not_generic_stir_fry(self) -> None:
        recipe = recipe_fixture("黑椒牛肉意面", ["牛肉片", "意面"])
        flow = _build_flow(recipe)

        self.assertEqual(len(flow), 6)
        self.assertTrue(any("面汤" in step for step in flow))
        self.assertTrue(any("逆纹" in step for step in flow))

    def test_mapo_tofu_flow_preserves_signature_technique(self) -> None:
        recipe = recipe_fixture("麻婆豆腐", ["豆腐", "牛肉末"])
        flow = _build_flow(recipe)

        self.assertTrue(any("豆瓣酱" in step for step in flow))
        self.assertTrue(any("分次淋入水淀粉" in step for step in flow))

    def test_mapo_tofu_does_not_add_a_second_meat_variant(self) -> None:
        recipe = recipe_fixture("麻婆豆腐", ["豆腐", "牛肉末"])
        maintained, _ = _maintain_recipe(
            recipe,
            ["猪肉末", "豆瓣酱", "淀粉"],
            [{"did": "source-1"}],
            "2026-08-19T00:00:00+00:00",
        )

        self.assertNotIn("猪肉末", maintained["ingredients"]["important"])
        self.assertIn("淀粉", maintained["ingredients"]["seasoning"])

    def test_seaweed_egg_soup_uses_an_egg_ribbon_step(self) -> None:
        recipe = recipe_fixture("紫菜蛋汤", ["鸡蛋", "紫菜"])
        flow = _build_flow(recipe)

        self.assertTrue(any("缓慢淋入蛋液" in step for step in flow))
        self.assertTrue(all("淀粉" not in step for step in flow))


if __name__ == "__main__":
    unittest.main()
