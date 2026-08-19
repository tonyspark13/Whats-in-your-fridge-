from __future__ import annotations

import unittest

from backend.app.services.action_ontology import classify_action, summarize_action_ontology


class ActionOntologyTests(unittest.TestCase):
    def test_classifies_multi_intent_method_step(self) -> None:
        result = classify_action("清洗并切配主要食材")

        self.assertEqual(result["primary_action"], "wash")
        self.assertIn("cut", result["action_types"])
        self.assertIn("wash", result["action_types"])

    def test_summarizes_action_type_coverage(self) -> None:
        report = summarize_action_ontology(
            [
                {"name": "炒菜", "methods": [{"step": 1, "action": "锅中爆香葱姜并煸炒主料"}]},
                {"name": "蒸菜", "methods": [{"step": 1, "action": "水开后入锅蒸至熟透"}]},
            ]
        )

        self.assertEqual(report["total_method_steps"], 2)
        self.assertIn("stir_fry", report["action_type_coverage"]["covered_types"])
        self.assertIn("steam", report["action_type_coverage"]["covered_types"])
        self.assertEqual(len(report["recipes"]), 2)
        self.assertEqual(report["structured_action_mapping"]["coverage_percentage"], 100.0)

    def test_unknown_action_is_reported_instead_of_defaulting_to_mix(self) -> None:
        result = classify_action("完成最后处理")

        self.assertFalse(result["matched"])
        self.assertIsNone(result["primary_action"])
        self.assertEqual(result["action_types"], [])

        report = summarize_action_ontology([{"name": "未知动作菜", "methods": [{"step": 1, "action": "完成最后处理"}]}])
        self.assertEqual(report["structured_action_mapping"]["unmatched_steps"], 1)
        self.assertEqual(report["action_type_coverage"]["covered_count"], 0)


if __name__ == "__main__":
    unittest.main()
