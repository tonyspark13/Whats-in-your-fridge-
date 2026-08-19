from __future__ import annotations

from collections import Counter
import math
from typing import Any

from .action_ontology import structured_actions_from_methods
from .local_recipe_import import INGREDIENT_LEVELS
from .normalization import normalize_ingredient_name
from .ontology import classify_ingredient


RELIABILITY_MODEL_VERSION = "2026-08-18.recipe-reliability.v1"
REQUIRED_SOURCE_FIELDS = {
    "name",
    "aliases",
    "cuisine",
    "category",
    "ingredients",
    "methods",
    "difficulty",
    "time_minutes",
    "tags",
}
RELIABILITY_WEIGHTS = {
    "external_provenance": 0.30,
    "schema_completeness": 0.15,
    "ingredient_ontology": 0.15,
    "action_mapping": 0.15,
    "method_specificity": 0.15,
    "internal_consistency": 0.10,
}


RESEARCH_REFERENCES = {
    "w3c_prov": {
        "url": "https://www.w3.org/TR/prov-o/",
        "role": "Provenance model: retain source entity, generation activity, and assessment trace.",
    },
    "schema_recipe": {
        "url": "https://schema.org/Recipe",
        "role": "Recipe structure reference for ingredients, instructions, time, category, and cuisine.",
    },
    "foodon": {
        "url": "https://www.nature.com/articles/s41538-018-0032-6",
        "role": "Food ontology reference for ingredient hierarchy, processing, and traceability.",
    },
    "recipedb": {
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC7687679/",
        "role": "Structured recipe research covering ingredients, processes, cuisine, and known extraction limits.",
    },
    "china_cuisine_standards": {
        "url": "https://www.ccas.com.cn/site/content/203981.html",
        "role": "Chinese Cuisine Association guidance separating ingredient, process, and dish standards.",
    },
}


OFFICIAL_RECIPE_EVIDENCE: dict[str, dict[str, Any]] = {
    "番茄炒蛋": {
        "strength": 0.75,
        "match": "name_alias_and_core_ingredients",
        "sources": [
            "https://www.nhc.gov.cn/cms-search/downFiles/41e91bcfecd8419d89d1f7ee805fb84a.pdf",
        ],
        "note": "National Health Commission dietary material lists 西红柿炒鸡蛋 with tomato and egg quantities.",
    },
    "麻婆豆腐": {
        "strength": 0.85,
        "match": "name_core_ingredients_and_key_technique",
        "sources": [
            "https://lzhbwg.mofcom.gov.cn/edi_ecms_web_front/thb/detail/f7ab3a6e7ea0426d8fd104fc7c93df79",
        ],
        "note": "Ministry of Commerce heritage material describes tofu, doubanjiang, fermented black bean, chili, peppercorn, minced beef, and thickening technique.",
    },
    "宫保鸡丁": {
        "strength": 0.85,
        "match": "name_and_core_ingredients_multiple_official_sources",
        "sources": [
            "https://www.moe.gov.cn/jyb_xwfb/xw_zt/moe_357/s6211/s6329/s6365/201404/t20140418_167458.html",
            "https://wjw.xinjiang.gov.cn/hfpc/spaq/202510/1b0e4aca73b345ef9ddb473899c23b1b/files/7.15-17%E5%B2%81%EF%BC%88%E9%AB%98%E4%B8%AD%EF%BC%89%E7%A7%8B%E5%86%AC%E5%AD%A3%E5%B8%A6%E9%87%8F%E9%A3%9F%E8%B0%B1%EF%BC%88%E8%AF%95%E8%A1%8C%EF%BC%89.pdf",
        ],
        "note": "Official education and health materials identify chicken and peanuts, with one source also listing cucumber and carrot.",
    },
}


def method_frequencies(recipes: list[dict[str, Any]]) -> Counter[str]:
    return Counter(
        str(method.get("action") or "").strip()
        for recipe in recipes
        for method in recipe.get("methods", [])
        if isinstance(method, dict) and str(method.get("action") or "").strip()
    )


def assess_recipe_reliability(
    recipe: dict[str, Any],
    frequencies: Counter[str],
    validation_errors: list[str] | None = None,
) -> dict[str, Any]:
    ingredients = list(_raw_ingredients(recipe))
    mapped_ingredients = sum(1 for name in ingredients if classify_ingredient(normalize_ingredient_name(name)))
    structured_actions = structured_actions_from_methods(recipe.get("methods", []))
    matched_actions = sum(1 for action in structured_actions if action["matched"])
    evidence = OFFICIAL_RECIPE_EVIDENCE.get(str(recipe.get("name") or "").strip())

    dimensions = {
        "external_provenance": evidence["strength"] if evidence else 0.25,
        "schema_completeness": len(REQUIRED_SOURCE_FIELDS.intersection(recipe)) / len(REQUIRED_SOURCE_FIELDS),
        "ingredient_ontology": mapped_ingredients / len(ingredients) if ingredients else 0.0,
        "action_mapping": matched_actions / len(structured_actions) if structured_actions else 0.0,
        "method_specificity": _method_specificity(recipe, frequencies),
        "internal_consistency": 0.0 if validation_errors else 1.0,
    }
    confidence = round(sum(dimensions[key] * RELIABILITY_WEIGHTS[key] for key in RELIABILITY_WEIGHTS), 4)
    return {
        "name": recipe.get("name"),
        "model_version": RELIABILITY_MODEL_VERSION,
        "confidence": confidence,
        "grade": _grade(confidence),
        "verified": False,
        "dimensions": {key: round(value, 4) for key, value in dimensions.items()},
        "external_evidence": evidence or {
            "strength": 0.25,
            "match": "dataset_provenance_only",
            "sources": [],
            "note": "No recipe-specific authoritative source was attached; confidence is capped by provenance quality.",
        },
        "validation_errors": validation_errors or [],
    }


def _raw_ingredients(recipe: dict[str, Any]):
    ingredients = recipe.get("ingredients", {})
    if not isinstance(ingredients, dict):
        return
    for level in INGREDIENT_LEVELS:
        values = ingredients.get(level, [])
        if not isinstance(values, list):
            continue
        for value in values:
            if isinstance(value, dict):
                name = str(value.get("name") or "").strip()
            else:
                name = str(value).strip()
            if name:
                yield name


def _method_specificity(recipe: dict[str, Any], frequencies: Counter[str]) -> float:
    method_texts = [
        str(method.get("action") or "").strip()
        for method in recipe.get("methods", [])
        if isinstance(method, dict) and str(method.get("action") or "").strip()
    ]
    if not method_texts:
        return 0.0
    max_frequency = max(frequencies.values(), default=1)
    if max_frequency <= 1:
        return 1.0
    scores = [1.0 - math.log(max(1, frequencies[text])) / math.log(max_frequency) for text in method_texts]
    return sum(scores) / len(scores)


def _grade(confidence: float) -> str:
    if confidence >= 0.85:
        return "high"
    if confidence >= 0.70:
        return "medium"
    return "limited"
