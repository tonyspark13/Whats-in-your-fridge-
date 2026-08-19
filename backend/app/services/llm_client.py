from __future__ import annotations

import json
import os
from pathlib import Path
import socket
import time
from typing import Any
from urllib.error import HTTPError
from urllib import request

from dotenv import load_dotenv


load_dotenv(Path(__file__).resolve().parents[2] / ".env")


RECIPE_IMPORT_SYSTEM_PROMPT = """You are a Chinese culinary knowledge-base builder.
Return only valid JSON. Do not include Markdown.
For every dish name, produce one normalized recipe object using this exact shape:
{
  "name": "...",
  "cuisines": ["..."],
  "categories": ["...", "炒/煎/炸/蒸/烤/红烧/炖/煮/凉拌/腌制"],
  "ingredients": {
    "core": ["核心食材"],
    "important": ["重要辅助食材"],
    "substitutable": {"食材": ["替代食材"]},
    "seasoning": ["盐", "生抽"],
    "oil": ["食用油"]
  },
  "methods": ["炒"],
  "actions": [{"name": "动作", "time_seconds": 120, "heat": "中火"}],
  "flow": ["备料", "烹饪节点", "出锅"],
  "time_minutes": 15,
  "difficulty": "easy|medium|hard",
  "flavor_profile": ["咸鲜", "酸甜"],
  "source": {"type": "llm_import", "confidence": 0.8}
}
"""

RECIPE_SKELETON_SYSTEM_PROMPT = """You are a Chinese culinary knowledge-base builder.
Return only valid JSON. Do not include Markdown.
For every dish name, produce a compact recipe skeleton using this exact shape:
{
  "name": "...",
  "cuisines": ["..."],
  "categories": ["...", "炒/煎/炸/蒸/烤/红烧/炖/煮/凉拌/腌制"],
  "ingredients": {
    "core": ["核心食材"],
    "important": ["重要辅助食材"],
    "substitutable": {},
    "seasoning": ["盐", "生抽"],
    "oil": ["食用油"]
  },
  "methods": ["炒"],
  "difficulty": "easy|medium|hard",
  "time_minutes": 15
}
"""

RECIPE_ENRICHMENT_SYSTEM_PROMPT = """You are a Chinese culinary knowledge-base builder.
Return only valid JSON. Do not include Markdown.
For every recipe skeleton, enrich it with only these fields:
{
  "name": "...",
  "actions": [{"name": "动作", "time_seconds": 120, "heat": "中火"}],
  "flow": ["动作"],
  "flavor_profile": ["咸鲜", "酸甜"],
  "ingredient_ontology": {
    "食材": {"category": "分类", "aliases": [], "substitutes": [], "flavor_profile": []}
  },
  "substitutes": {"食材": ["替代食材"]}
}
Use the provided skeleton ingredients. Do not repeat long descriptions.
"""


DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"
DEFAULT_OPENAI_MODEL = "gpt-4.1-mini"
DEFAULT_REQUEST_TIMEOUT_SECONDS = 180
LLM_CALL_METRICS: list[dict[str, Any]] = []
RECIPE_RESPONSE_KEYS = ("recipes", "skeletons", "enrichments", "dishs", "dishes", "items", "data")


class LlmStageError(ValueError):
    def __init__(self, error_type: str, stage: str, message: str, expected: int | None = None, received: int | None = None) -> None:
        super().__init__(message)
        self.error_type = error_type
        self.batch_stage = stage
        self.expected = expected
        self.received = received


def get_llm_config(model: str | None = None) -> dict[str, str | bool]:
    base_url = os.environ.get("OPENAI_BASE_URL", DEFAULT_OPENAI_BASE_URL).strip().rstrip("/")
    selected_model = model or os.environ.get("OPENAI_MODEL", DEFAULT_OPENAI_MODEL)
    return {
        "provider": "chat_completions",
        "base_url": base_url,
        "model": selected_model,
        "has_api_key": bool(os.environ.get("OPENAI_API_KEY")),
    }


def get_request_timeout() -> int:
    value = os.environ.get("KITCHEN_LLM_REQUEST_TIMEOUT_SECONDS", str(DEFAULT_REQUEST_TIMEOUT_SECONDS))
    try:
        return max(1, int(value))
    except ValueError:
        return DEFAULT_REQUEST_TIMEOUT_SECONDS


def chat_completions_url(base_url: str) -> str:
    base_url = base_url.strip().rstrip("/")
    return base_url if base_url.endswith("/chat/completions") else f"{base_url}/chat/completions"


def reset_llm_call_metrics() -> None:
    LLM_CALL_METRICS.clear()


def get_llm_call_metrics() -> list[dict[str, Any]]:
    return list(LLM_CALL_METRICS)


def generate_recipes_with_llm(names: list[str], model: str | None = None) -> list[dict[str, Any]]:
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        if os.environ.get("KITCHEN_ALLOW_STUB_LLM") == "1":
            return [stub_recipe(name) for name in names]
        raise RuntimeError("OPENAI_API_KEY is not configured; set KITCHEN_ALLOW_STUB_LLM=1 only for local dry-run testing")

    config = get_llm_config(model)
    base_url = str(config["base_url"])
    selected_model = str(config["model"])
    skeletons = generate_recipe_skeletons_with_llm(api_key, base_url, selected_model, names)
    enrichments = enrich_recipe_skeletons_with_llm(api_key, base_url, selected_model, skeletons)
    return merge_recipe_stages(skeletons, enrichments)


def normalize_recipe_response(raw: dict[str, Any]) -> list[dict[str, Any]]:
    text = extract_chat_completion_text(raw)
    parsed = json.loads(text)
    if isinstance(parsed, dict):
        recipe_items = extract_recipe_items(parsed)
        if recipe_items is not None:
            parsed = recipe_items
        elif "name" in parsed:
            parsed = [parsed]
    if not isinstance(parsed, list):
        raise ValueError("LLM response must be a JSON array or an object containing recipes")
    return [normalize_recipe_response_item(item) for item in parsed if isinstance(item, dict)]


def parse_recipes_response(raw: dict[str, Any]) -> list[dict[str, Any]]:
    return normalize_recipe_response(raw)


def extract_recipe_items(parsed: dict[str, Any]) -> list[Any] | None:
    for key in RECIPE_RESPONSE_KEYS:
        if key in parsed:
            value = parsed[key]
            return value if isinstance(value, list) else [value]
    return None


def normalize_recipe_response_item(item: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(item)
    ingredients = normalized.get("ingredients")
    if isinstance(ingredients, dict):
        ingredients = dict(ingredients)
        substitutable = ingredients.get("substitutable")
        if isinstance(substitutable, dict):
            ingredients["substitutable"] = normalize_substitutable(substitutable)
        normalized["ingredients"] = ingredients
    return normalized


def normalize_substitutable(substitutable: dict[str, Any]) -> dict[str, list[str]]:
    normalized: dict[str, list[str]] = {}
    for ingredient, substitutes in substitutable.items():
        if isinstance(substitutes, list):
            values = [str(item).strip() for item in substitutes if str(item).strip()]
        elif substitutes is None:
            values = []
        else:
            values = [str(substitutes).strip()] if str(substitutes).strip() else []
        normalized[str(ingredient).strip()] = values
    return normalized


def generate_recipe_skeletons_with_llm(api_key: str, base_url: str, model: str, names: list[str]) -> list[dict[str, Any]]:
    raw = call_chat_completions_api(
        api_key,
        base_url,
        model,
        "skeleton",
        RECIPE_SKELETON_SYSTEM_PROMPT,
        f"Generate compact recipe skeleton JSON array for these dish names: {json.dumps(names, ensure_ascii=False)}",
    )
    skeletons = normalize_recipe_response(raw)
    validate_stage_cardinality("skeleton", names, skeletons)
    return skeletons


def enrich_recipe_skeletons_with_llm(api_key: str, base_url: str, model: str, skeletons: list[dict[str, Any]]) -> list[dict[str, Any]]:
    enrichments = request_recipe_enrichments(api_key, base_url, model, skeletons)
    missing = missing_enrichment_skeletons(skeletons, enrichments)
    if missing:
        enrichments.extend(request_recipe_enrichments(api_key, base_url, model, missing))
    validate_stage_cardinality("enrichment", [str(item.get("name", "")) for item in skeletons], enrichments)
    return enrichments


def request_recipe_enrichments(api_key: str, base_url: str, model: str, skeletons: list[dict[str, Any]]) -> list[dict[str, Any]]:
    raw = call_chat_completions_api(
        api_key,
        base_url,
        model,
        "enrichment",
        RECIPE_ENRICHMENT_SYSTEM_PROMPT,
        f"Generate enrichment JSON array for these recipe skeletons: {json.dumps(skeletons, ensure_ascii=False)}",
    )
    return normalize_recipe_response(raw)


def validate_stage_cardinality(stage: str, requested: list[str], returned: list[dict[str, Any]]) -> None:
    if len(requested) == len(returned):
        return
    raise LlmStageError(
        "CARDINALITY_MISMATCH",
        stage,
        f"{stage} returned {len(returned)} recipes for {len(requested)} requested recipes",
        expected=len(requested),
        received=len(returned),
    )


def missing_enrichment_skeletons(skeletons: list[dict[str, Any]], enrichments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    enriched_names = {item.get("name") for item in enrichments}
    return [item for item in skeletons if item.get("name") not in enriched_names]


def merge_recipe_stages(skeletons: list[dict[str, Any]], enrichments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    enrichment_by_name = {item.get("name"): item for item in enrichments if isinstance(item, dict)}
    recipes: list[dict[str, Any]] = []
    for skeleton in skeletons:
        recipe = dict(skeleton)
        enrichment = dict(enrichment_by_name.get(skeleton.get("name"), {}))
        substitutes = enrichment.pop("substitutes", None)
        recipe.update({key: value for key, value in enrichment.items() if key != "name"})
        ingredients = dict(recipe.get("ingredients", {}))
        if substitutes and not ingredients.get("substitutable"):
            ingredients["substitutable"] = normalize_substitutable(substitutes) if isinstance(substitutes, dict) else substitutes
        if isinstance(ingredients.get("substitutable"), dict):
            ingredients["substitutable"] = normalize_substitutable(ingredients["substitutable"])
        recipe["ingredients"] = ingredients
        recipe.setdefault("actions", [])
        recipe.setdefault("flow", [])
        recipe.setdefault("flavor_profile", [])
        recipe.setdefault("source", {"type": "llm_import_two_stage", "confidence": 0.8})
        recipes.append(recipe)
    return recipes


def call_chat_completions_api(api_key: str, base_url: str, model: str, stage: str, system_prompt: str, user_prompt: str) -> dict[str, Any]:
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "response_format": {"type": "json_object"},
    }
    started = time.perf_counter()
    try:
        response_payload = post_json(chat_completions_url(base_url), api_key, payload)
    except Exception as exc:
        annotate_stage_error(exc, stage)
        LLM_CALL_METRICS.append(call_metric(stage, time.perf_counter() - started, error=exc))
        raise
    latency_seconds = time.perf_counter() - started
    usage = response_payload.get("usage", {}) if isinstance(response_payload, dict) else {}
    LLM_CALL_METRICS.append(call_metric(stage, latency_seconds, usage=usage))
    return response_payload


def call_metric(stage: str, latency_seconds: float, usage: dict[str, Any] | None = None, error: Exception | None = None) -> dict[str, Any]:
    usage = usage or {}
    timeout = is_timeout_error(error) if error else False
    metric = {
        "stage": stage,
        "batch_stage": stage,
        "latency_seconds": round(latency_seconds, 3),
        "total_tokens": usage.get("total_tokens"),
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
        "timeout": timeout,
        "timeout_stage": stage if timeout else None,
    }
    if error:
        metric["error_type"] = stage_error_type(error)
    return metric


def annotate_stage_error(exc: Exception, stage: str) -> None:
    setattr(exc, "batch_stage", stage)
    if is_timeout_error(exc):
        setattr(exc, "timeout_stage", stage)


def is_timeout_error(exc: Exception | None) -> bool:
    return isinstance(exc, (TimeoutError, socket.timeout)) or (isinstance(exc, HTTPError) and exc.code == 524)


def stage_error_type(exc: Exception) -> str:
    if isinstance(exc, HTTPError):
        return f"HTTP_{exc.code}"
    return getattr(exc, "error_type", type(exc).__name__)


def post_json(url: str, api_key: str, payload: dict[str, Any]) -> dict[str, Any]:
    req = request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with request.urlopen(req, timeout=get_request_timeout()) as response:
        raw_body = response.read().decode("utf-8")
        print("LLM raw response:", raw_body)
        return json.loads(raw_body)


def extract_chat_completion_text(response_payload: dict[str, Any]) -> str:
    choices = response_payload.get("choices", [])
    if not choices:
        raise ValueError("Chat completions response did not contain choices")
    message = choices[0].get("message", {})
    content = message.get("content")
    if isinstance(content, str) and content.strip():
        return content
    if isinstance(content, list):
        chunks = [item.get("text", "") for item in content if isinstance(item, dict)]
        text = "".join(chunks)
        if text.strip():
            return text
    raise ValueError("Chat completions response did not contain text content")


def stub_recipe(name: str) -> dict[str, Any]:
    return {
        "name": name,
        "cuisines": ["待确认"],
        "categories": ["待确认"],
        "ingredients": {
            "core": [name],
            "important": [],
            "substitutable": {},
            "seasoning": ["盐"],
            "oil": ["食用油"],
        },
        "methods": ["待确认"],
        "actions": [
            {"name": "备料", "time_seconds": 120, "heat": "离火"},
            {"name": "烹饪", "time_seconds": 600, "heat": "中火"},
            {"name": "出锅", "time_seconds": 30, "heat": "离火"},
        ],
        "flow": ["备料", "烹饪", "出锅"],
        "time_minutes": 15,
        "difficulty": "medium",
        "flavor_profile": ["待确认"],
        "source": {"type": "local_stub_no_api_key", "confidence": 0.2},
    }
