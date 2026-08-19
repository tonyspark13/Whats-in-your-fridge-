from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.app.services.llm_client import (
    call_chat_completions_api,
    extract_chat_completion_text,
    get_llm_config,
)
from backend.scripts.import_world_recipes import ingredient_info


VERSION = "2026-08-19.world-recipes-zh.v1"
LATIN_RE = re.compile(r"[A-Za-z]")


def _chunks(items: list[str], size: int) -> list[list[str]]:
    return [items[index:index + size] for index in range(0, len(items), size)]


def _request_translations(
    items: list[str], kind: str, model: str | None, attempt: int = 0
) -> dict[str, str]:
    config = get_llm_config(model)
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is required for world recipe translation")

    if kind == "ingredient":
        instruction = (
            "Translate each ingredient into a concise, standard Simplified Chinese culinary term. "
            "Remove measurement, package, preparation, and serving qualifiers when they are accidentally part of the name. "
            "Keep the actual ingredient identity and specificity. Use Chinese transliteration for foreign culinary terms."
        )
    else:
        instruction = (
            "Translate each cooking instruction faithfully into natural Simplified Chinese. Preserve every action, quantity, "
            "temperature, duration, sequence, and doneness cue. Do not add or remove culinary information."
        )

    strict_retry = (
        " This is a strict retry: translate every remaining English word, including texture and preparation adjectives."
        if attempt else ""
    )
    prompt = f"""{instruction}{strict_retry}
Dish titles are not included and must not be created.
Every translation must contain no Latin letters. Use 摄氏度 instead of C/F temperature suffixes.
Return only this JSON shape: {{"translations":[{{"source":"exact input","zh":"Chinese translation"}}]}}.
Inputs: {json.dumps(items, ensure_ascii=False)}"""
    raw = call_chat_completions_api(
        api_key,
        str(config["base_url"]),
        str(config["model"]),
        f"world_recipe_{kind}_translation",
        "You are a precise culinary translator. Return valid JSON only and preserve source strings exactly.",
        prompt,
    )
    parsed = json.loads(extract_chat_completion_text(raw))
    rows = parsed.get("translations", []) if isinstance(parsed, dict) else []
    result = {
        str(row.get("source")): str(row.get("zh", "")).strip()
        for row in rows
        if isinstance(row, dict) and row.get("source") in items and str(row.get("zh", "")).strip()
    }
    missing = sorted(set(items) - set(result))
    invalid = sorted(source for source, zh in result.items() if LATIN_RE.search(zh))
    valid = {source: zh for source, zh in result.items() if source not in invalid}
    retry = sorted(set(missing + invalid))
    if retry and attempt < 2:
        valid.update(_request_translations(retry, kind, model, attempt + 1))
        return valid
    if retry:
        raise ValueError(f"translation batch failed after retries: {retry[:5]}")
    return valid


def build_translation_data(patch_path: Path, output_path: Path, batch_size: int, model: str | None) -> dict[str, Any]:
    document = json.loads(patch_path.read_text(encoding="utf-8"))
    recipes = document["recipes"]
    ingredients = sorted({
        item
        for recipe in recipes
        for level in ("core", "important", "seasoning", "oil")
        for item in recipe.get("ingredients", {}).get(level, [])
        if LATIN_RE.search(item)
    })
    methods = sorted({
        step
        for recipe in recipes
        for step in recipe.get("methods", [])
        if LATIN_RE.search(step)
    })

    ingredient_translations: dict[str, str] = {}
    method_translations: dict[str, str] = {}
    if output_path.exists():
        existing = json.loads(output_path.read_text(encoding="utf-8"))
        ingredient_translations = {
            source: entry["zh"]
            for source, entry in existing.get("ingredients", {}).items()
            if isinstance(entry, dict) and entry.get("zh")
        }
        method_translations = {
            source: zh for source, zh in existing.get("methods", {}).items() if zh
        }

    remaining_ingredients = [item for item in ingredients if item not in ingredient_translations]
    remaining_methods = [item for item in methods if item not in method_translations]
    for batch in _chunks(remaining_ingredients, batch_size):
        ingredient_translations.update(_request_translations(batch, "ingredient", model))
        _write_checkpoint(output_path, ingredient_translations, method_translations, model)
    for batch in _chunks(remaining_methods, batch_size):
        method_translations.update(_request_translations(batch, "method", model))
        _write_checkpoint(output_path, ingredient_translations, method_translations, model)

    data = _translation_document(ingredient_translations, method_translations, model)
    output_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def _translation_document(
    ingredients: dict[str, str], methods: dict[str, str], model: str | None
) -> dict[str, Any]:
    config = get_llm_config(model)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "version": VERSION,
        "model": config["model"],
        "policy": "Dish names and source evidence stay original; visible ingredients and cooking instructions are faithfully translated.",
        "ingredients": {
            source: {
                "zh": zh,
                "category": ingredient_info(source)["category"],
                "source_alias": source,
            }
            for source, zh in sorted(ingredients.items())
        },
        "methods": dict(sorted(methods.items())),
    }


def _write_checkpoint(
    output_path: Path, ingredients: dict[str, str], methods: dict[str, str], model: str | None
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(_translation_document(ingredients, methods, model), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Translate visible world recipe content into Simplified Chinese.")
    parser.add_argument(
        "--patch",
        type=Path,
        default=ROOT / "backend" / "reports" / "world_recipes_120_patch.json",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "backend" / "data" / "world_recipe_zh_translation.json",
    )
    parser.add_argument("--batch-size", type=int, default=80)
    parser.add_argument("--model")
    args = parser.parse_args()
    result = build_translation_data(args.patch, args.output, args.batch_size, args.model)
    print(json.dumps({
        "ingredient_translations": len(result["ingredients"]),
        "method_translations": len(result["methods"]),
        "output": str(args.output),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
