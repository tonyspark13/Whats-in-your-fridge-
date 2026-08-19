from __future__ import annotations

from pathlib import Path
import sys
import unittest
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from unittest.mock import patch

from backend.app.services.llm_client import (
    LlmStageError,
    call_chat_completions_api,
    chat_completions_url,
    extract_chat_completion_text,
    generate_recipes_with_llm,
    get_llm_call_metrics,
    get_llm_config,
    normalize_recipe_response,
    reset_llm_call_metrics,
)
from backend.app.services.recipe_import import process_generated_recipes
from backend.app.repository import connect, create_schema


class LlmClientTests(unittest.TestCase):
    def test_config_uses_chat_completions_provider(self) -> None:
        config = get_llm_config("gpt-test")
        self.assertEqual(config["provider"], "chat_completions")
        self.assertEqual(config["model"], "gpt-test")

    def test_base_url_appends_chat_completions(self) -> None:
        self.assertEqual(chat_completions_url("https://api.example.com/v1"), "https://api.example.com/v1/chat/completions")

    def test_full_endpoint_is_preserved(self) -> None:
        self.assertEqual(chat_completions_url("https://api.example.com/v1/chat/completions"), "https://api.example.com/v1/chat/completions")

    def test_extract_chat_completion_text(self) -> None:
        payload = {"choices": [{"message": {"content": "{\"recipes\": []}"}}]}
        self.assertEqual(extract_chat_completion_text(payload), "{\"recipes\": []}")

    def test_single_recipe_object_is_wrapped_as_list(self) -> None:
        skeleton_response = {
            "choices": [
                {
                    "message": {
                        "content": "{\"name\":\"番茄炒鸡蛋\",\"ingredients\":{\"core\":[\"番茄\",\"鸡蛋\"]},\"methods\":[\"炒\"],\"difficulty\":\"easy\",\"time_minutes\":10}"
                    }
                }
            ]
        }
        enrichment_response = {
            "choices": [
                {
                    "message": {
                        "content": "{\"name\":\"番茄炒鸡蛋\",\"actions\":[{\"name\":\"翻炒\",\"time_seconds\":120,\"heat\":\"中火\"}],\"flow\":[\"翻炒\"],\"flavor_profile\":[\"咸鲜\"]}"
                    }
                }
            ]
        }
        with patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"}, clear=False):
            with patch("backend.app.services.llm_client.call_chat_completions_api", side_effect=[skeleton_response, enrichment_response]):
                recipes = generate_recipes_with_llm(["番茄炒鸡蛋"], model="test-model")
        self.assertEqual(len(recipes), 1)
        self.assertEqual(recipes[0]["name"], "番茄炒鸡蛋")
        self.assertEqual(recipes[0]["actions"][0]["name"], "翻炒")

    def test_skeleton_dishs_and_string_substitutable_import_success(self) -> None:
        skeleton_response = {
            "choices": [
                {
                    "message": {
                        "content": (
                            "{\"dishs\":[{\"name\":\"番茄炒鸡蛋\","
                            "\"cuisines\":[\"家常菜\"],\"categories\":[\"炒\"],"
                            "\"ingredients\":{\"core\":[\"番茄\",\"鸡蛋\"],"
                            "\"important\":[],\"substitutable\":{\"番茄\":\"小番茄\",\"鸡蛋\":\"鸭蛋\"},"
                            "\"seasoning\":[\"盐\"],\"oil\":[\"食用油\"]},"
                            "\"methods\":[\"炒\"],\"difficulty\":\"easy\",\"time_minutes\":10}]}"
                        )
                    }
                }
            ]
        }
        enrichment_response = {
            "choices": [
                {
                    "message": {
                        "content": (
                            "{\"recipes\":[{\"name\":\"番茄炒鸡蛋\","
                            "\"actions\":[{\"name\":\"备料\",\"time_seconds\":120,\"heat\":\"无火\"},"
                            "{\"name\":\"翻炒\",\"time_seconds\":480,\"heat\":\"中火\"}],"
                            "\"flow\":[\"备料\",\"翻炒\"],\"flavor_profile\":[\"咸鲜\",\"酸甜\"]}]}"
                        )
                    }
                }
            ]
        }
        with patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"}, clear=False):
            with patch("backend.app.services.llm_client.call_chat_completions_api", side_effect=[skeleton_response, enrichment_response]):
                recipes = generate_recipes_with_llm(["番茄炒鸡蛋"], model="test-model")

        self.assertEqual(recipes[0]["ingredients"]["substitutable"]["番茄"], ["小番茄"])
        with connect(":memory:") as conn:
            create_schema(conn)
            result = process_generated_recipes(conn, ["番茄炒鸡蛋"], recipes, dry_run=True)
        self.assertEqual(result["imported_count"], 1)
        self.assertEqual(result["failed_count"], 0)

    def test_items_response(self) -> None:
        raw = {"choices": [{"message": {"content": "{\"items\":[{\"name\":\"番茄炒鸡蛋\"}]}"}}]}
        recipes = normalize_recipe_response(raw)
        self.assertEqual([item["name"] for item in recipes], ["番茄炒鸡蛋"])

    def test_data_response(self) -> None:
        raw = {"choices": [{"message": {"content": "{\"data\":[{\"name\":\"红烧排骨\"}]}"}}]}
        recipes = normalize_recipe_response(raw)
        self.assertEqual([item["name"] for item in recipes], ["红烧排骨"])

    def test_batch_cardinality_mismatch(self) -> None:
        skeleton_response = {
            "choices": [
                {
                    "message": {
                        "content": (
                            "{\"recipes\":[{\"name\":\"番茄炒鸡蛋\","
                            "\"ingredients\":{\"core\":[\"番茄\"]},"
                            "\"methods\":[\"炒\"],\"difficulty\":\"easy\",\"time_minutes\":10}]}"
                        )
                    }
                }
            ]
        }
        with patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"}, clear=False):
            with patch("backend.app.services.llm_client.call_chat_completions_api", return_value=skeleton_response):
                with self.assertRaises(LlmStageError) as raised:
                    generate_recipes_with_llm(["番茄炒鸡蛋", "红烧排骨"], model="test-model")
        self.assertEqual(raised.exception.error_type, "CARDINALITY_MISMATCH")
        self.assertEqual(raised.exception.expected, 2)
        self.assertEqual(raised.exception.received, 1)
        self.assertEqual(raised.exception.batch_stage, "skeleton")

    def test_partial_enrichment_recovery(self) -> None:
        skeleton_response = {
            "choices": [
                {
                    "message": {
                        "content": (
                            "{\"recipes\":["
                            "{\"name\":\"番茄炒鸡蛋\",\"ingredients\":{\"core\":[\"番茄\",\"鸡蛋\"]},\"methods\":[\"炒\"],\"difficulty\":\"easy\",\"time_minutes\":10},"
                            "{\"name\":\"红烧排骨\",\"ingredients\":{\"core\":[\"猪排骨\"]},\"methods\":[\"红烧\"],\"difficulty\":\"medium\",\"time_minutes\":45}"
                            "]}"
                        )
                    }
                }
            ]
        }
        first_enrichment = {
            "choices": [
                {
                    "message": {
                        "content": (
                            "{\"recipes\":[{\"name\":\"番茄炒鸡蛋\","
                            "\"actions\":[{\"name\":\"炒蛋\",\"time_seconds\":120,\"heat\":\"中火\"}],"
                            "\"flow\":[\"炒蛋\"],\"flavor_profile\":[\"咸鲜\"]}]}"
                        )
                    }
                }
            ]
        }
        recovery_enrichment = {
            "choices": [
                {
                    "message": {
                        "content": (
                            "{\"recipes\":[{\"name\":\"红烧排骨\","
                            "\"actions\":[{\"name\":\"红烧\",\"time_seconds\":1800,\"heat\":\"中火\"}],"
                            "\"flow\":[\"红烧\"],\"flavor_profile\":[\"咸鲜\"]}]}"
                        )
                    }
                }
            ]
        }
        with patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"}, clear=False):
            with patch(
                "backend.app.services.llm_client.call_chat_completions_api",
                side_effect=[skeleton_response, first_enrichment, recovery_enrichment],
            ) as mocked:
                recipes = generate_recipes_with_llm(["番茄炒鸡蛋", "红烧排骨"], model="test-model")
        self.assertEqual(mocked.call_count, 3)
        self.assertEqual([recipe["name"] for recipe in recipes], ["番茄炒鸡蛋", "红烧排骨"])
        self.assertEqual(recipes[1]["actions"][0]["name"], "红烧")

    def test_stage_timeout_metrics(self) -> None:
        reset_llm_call_metrics()
        timeout = HTTPError("https://api.example.com", 524, "timeout", {}, None)
        with patch("backend.app.services.llm_client.post_json", side_effect=timeout):
            with self.assertRaises(HTTPError):
                call_chat_completions_api("key", "https://api.example.com/v1", "test-model", "skeleton", "system", "user")
        metrics = get_llm_call_metrics()
        self.assertEqual(metrics[-1]["batch_stage"], "skeleton")
        self.assertEqual(metrics[-1]["timeout_stage"], "skeleton")
        self.assertEqual(metrics[-1]["error_type"], "HTTP_524")


if __name__ == "__main__":
    unittest.main()
