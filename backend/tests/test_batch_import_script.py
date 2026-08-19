from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest
from urllib.error import HTTPError
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.scripts.batch_import_recipes import chunked, failed_batch_result, generate_with_retry, main, should_retry


class BatchImportScriptTests(unittest.TestCase):
    def test_chunked_splits_recipe_names(self) -> None:
        self.assertEqual(chunked(["a", "b", "c", "d", "e"], 3), [["a", "b", "c"], ["d", "e"]])

    def test_retry_only_for_configured_http_codes(self) -> None:
        retryable = HTTPError("https://api.example.com", 524, "timeout", {}, None)
        non_retryable = HTTPError("https://api.example.com", 400, "bad request", {}, None)
        self.assertTrue(should_retry(retryable))
        self.assertFalse(should_retry(non_retryable))

    def test_failed_batch_result_marks_all_names_failed(self) -> None:
        result = failed_batch_result(["番茄炒鸡蛋", "红烧排骨"], RuntimeError("boom"))
        self.assertEqual(result["imported_count"], 0)
        self.assertEqual(result["failed_count"], 2)
        self.assertEqual([item["name"] for item in result["failed"]], ["番茄炒鸡蛋", "红烧排骨"])
        self.assertIn("error_type", result["failed"][0])

    def test_524_retry_halves_then_single_recipe_retry(self) -> None:
        timeout = HTTPError("https://api.example.com", 524, "timeout", {}, None)

        def generated(names: list[str], model: str | None = None) -> list[dict[str, str]]:
            if names in (["a", "b", "c", "d"], ["a", "b"]):
                raise timeout
            return [{"name": name} for name in names]

        with patch("backend.scripts.batch_import_recipes.time.sleep"), patch(
            "backend.scripts.batch_import_recipes.generate_recipes_with_llm", side_effect=generated
        ):
            recipes, failures = generate_with_retry(["a", "b", "c", "d"], model="test-model")

        self.assertEqual([recipe["name"] for recipe in recipes], ["a", "b", "c", "d"])
        self.assertEqual(failures, [])

    def test_20_recipe_batch_import_dry_run_with_stub_llm(self) -> None:
        seed_path = ROOT / "data" / "recipe_seed_20.json"
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "kitchen.db"
            report_path = Path(tmpdir) / "report.json"
            argv = [
                "batch_import_recipes.py",
                str(seed_path),
                "--dry-run",
                "--db",
                str(db_path),
                "--report",
                str(report_path),
                "--batch-size",
                "5",
            ]
            with patch.object(sys, "argv", argv), patch.dict(
                "os.environ", {"KITCHEN_ALLOW_STUB_LLM": "1", "OPENAI_API_KEY": ""}, clear=False
            ):
                main()

            report = json.loads(report_path.read_text(encoding="utf-8"))
        self.assertEqual(report["requested_count"], 20)
        self.assertEqual(report["batch_count"], 4)
        self.assertEqual(report["failed_recipes"], [])


if __name__ == "__main__":
    unittest.main()
