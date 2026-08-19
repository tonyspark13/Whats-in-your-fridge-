from __future__ import annotations

from collections import Counter
import math
from typing import Any

from .normalization import normalize_ingredient_name
from .ontology import classify_ingredient


REQUIRED_RECIPE_FIELDS = {"name", "ingredients", "methods", "actions", "flow", "time_minutes", "difficulty", "flavor_profile"}
INGREDIENT_LEVELS = ("core", "important", "seasoning", "oil")
HEAT_ALIASES = {
    "无火": "none",
    "无": "none",
    "室温": "none",
    "离火": "none",
    "不开火": "none",
    "小火": "low",
    "中小火": "medium_low",
    "中火": "medium",
    "中高火": "medium_high",
    "大火": "high",
    "高火": "high",
}


def normalize_recipe_shape(recipe: dict[str, Any]) -> dict[str, Any]:
    recipe = dict(recipe)
    ingredients = dict(recipe.get("ingredients", {}))
    if "essential" in ingredients and "core" not in ingredients:
        ingredients["core"] = ingredients["essential"]
    if "optional" in ingredients and "important" not in ingredients:
        ingredients["important"] = ingredients["optional"]
    for level in INGREDIENT_LEVELS:
        ingredients.setdefault(level, [])
    ingredients.setdefault("substitutable", {})
    recipe["ingredients"] = ingredients
    recipe.setdefault("cuisines", [])
    recipe.setdefault("categories", [])
    if not isinstance(recipe.get("source", {}), dict):
        recipe["source"] = {}
    if not isinstance(recipe.get("quality", {}), dict):
        recipe["quality"] = {}
    recipe.setdefault("source", {"type": "llm_import", "confidence": 0.75})
    return recipe


def normalize_heat(value: Any) -> str:
    text = str(value).strip()
    return HEAT_ALIASES.get(text, text)


def normalize_action_consistency(recipe: dict[str, Any]) -> list[str]:
    warnings: list[str] = []
    actions = recipe.get("actions", [])
    if isinstance(actions, list):
        total_seconds = 0
        action_names: list[str] = []
        for action in actions:
            if not isinstance(action, dict):
                continue
            if action.get("name"):
                action_names.append(str(action["name"]).strip())
            if "heat" in action:
                normalized_heat = normalize_heat(action["heat"])
                if normalized_heat != action["heat"]:
                    warnings.append(f"normalized heat '{action['heat']}' to '{normalized_heat}'")
                    action["heat"] = normalized_heat
            try:
                total_seconds += max(0, int(action.get("time_seconds", 0)))
            except (TypeError, ValueError):
                pass
        if total_seconds:
            calculated_minutes = max(1, math.ceil(total_seconds / 60))
            if recipe.get("time_minutes") != calculated_minutes:
                warnings.append(f"corrected time_minutes from {recipe.get('time_minutes')} to {calculated_minutes}")
                recipe["time_minutes"] = calculated_minutes
        flow = recipe.get("flow", [])
        if action_names and (not isinstance(flow, list) or not _flow_is_action_name_list(flow, action_names)):
            recipe["flow"] = action_names
            warnings.append("normalized flow to action name list")
    return warnings


def _flow_is_action_name_list(flow: list[Any], action_names: list[str]) -> bool:
    action_name_set = set(action_names)
    return all(isinstance(item, str) and item.strip() in action_name_set for item in flow)


def validate_recipe(recipe: dict[str, Any]) -> dict[str, Any]:
    recipe = normalize_recipe_shape(recipe)
    errors: list[str] = []
    warnings: list[str] = normalize_action_consistency(recipe)

    missing_fields = sorted(REQUIRED_RECIPE_FIELDS - set(recipe))
    if missing_fields:
        errors.append(f"missing recipe fields: {', '.join(missing_fields)}")

    ingredients = recipe.get("ingredients", {})
    if not ingredients.get("core"):
        errors.append("ingredients.core / essential must contain at least one ingredient")
    if "important" not in ingredients:
        warnings.append("ingredients.important / optional is missing")

    uncategorized: list[str] = []
    for level in INGREDIENT_LEVELS:
        values = ingredients.get(level, [])
        if not isinstance(values, list):
            errors.append(f"ingredients.{level} must be a list")
            continue
        level_ingredients: list[str] = []
        for value in values:
            normalized = normalize_ingredient_name(str(value))
            ontology_match = classify_ingredient(normalized)
            level_ingredients.append(ontology_match["canonical"] if ontology_match else normalized)
            if ontology_match is None:
                uncategorized.append(normalized)
        if level in ("core", "important", "seasoning"):
            duplicates = sorted(item for item, count in Counter(level_ingredients).items() if item and count > 1)
            if duplicates:
                errors.append(f"duplicate ingredient names in ingredients.{level}: {', '.join(duplicates)}")

    if uncategorized:
        warnings.append(f"uncategorized ingredients: {', '.join(sorted(set(uncategorized)))}")

    actions = recipe.get("actions", [])
    if not isinstance(actions, list) or not actions:
        errors.append("actions must be a non-empty list")
    else:
        for index, action in enumerate(actions, start=1):
            if not isinstance(action, dict):
                errors.append(f"actions[{index}] must be an object")
                continue
            if not action.get("name"):
                errors.append(f"actions[{index}].name is required")
            if "time_seconds" not in action:
                errors.append(f"actions[{index}].time_seconds is required")
            if "heat" not in action:
                errors.append(f"actions[{index}].heat is required")

    flow = recipe.get("flow", [])
    if not isinstance(flow, list) or not flow:
        errors.append("flow must be a non-empty list")

    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "recipe": recipe,
    }


def validate_recipes(recipes: list[dict[str, Any]]) -> dict[str, Any]:
    results = [validate_recipe(recipe) for recipe in recipes]
    return {
        "valid": all(item["valid"] for item in results),
        "results": results,
        "summary": {
            "total": len(results),
            "valid": sum(1 for item in results if item["valid"]),
            "invalid": sum(1 for item in results if not item["valid"]),
        },
    }
