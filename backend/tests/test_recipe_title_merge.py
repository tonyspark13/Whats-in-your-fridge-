from __future__ import annotations

import unittest

from backend.scripts.merge_recipe_title_synonyms import merge_recipe_payload


class RecipeTitleMergeTests(unittest.TestCase):
    def test_merge_preserves_aliases_references_and_canonical_content(self) -> None:
        canonical = {
            "name": "番茄炒蛋",
            "aliases": ["西红柿炒蛋"],
            "ingredients": {"core": ["番茄", "鸡蛋"]},
            "source": {"type": "research", "references": ["https://primary.example"]},
            "quality": {"confidence": 0.9, "maintenance": {}},
        }
        synonym = {
            "name": "番茄炒鸡蛋",
            "aliases": ["西红柿炒鸡蛋"],
            "ingredients": {"core": ["鸡蛋", "番茄", "葱"]},
            "source": {"type": "seed", "references": ["https://secondary.example"]},
            "quality": {"confidence": 0.7},
        }

        result = merge_recipe_payload(
            canonical,
            [synonym],
            reason="same title",
            merged_at="2026-08-19T00:00:00+00:00",
        )

        self.assertEqual(result["ingredients"], canonical["ingredients"])
        self.assertEqual(
            result["aliases"],
            ["番茄炒鸡蛋", "西红柿炒蛋", "西红柿炒鸡蛋"],
        )
        self.assertEqual(
            result["source"]["references"],
            ["https://primary.example", "https://secondary.example"],
        )
        self.assertEqual(result["quality"]["confidence"], 0.9)
        self.assertEqual(
            result["source"]["merged_title_records"][0]["name"],
            "番茄炒鸡蛋",
        )


if __name__ == "__main__":
    unittest.main()
