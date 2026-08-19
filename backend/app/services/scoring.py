from __future__ import annotations

from collections import Counter
from typing import Any, Optional


def recipe_name(recipe: dict[str, Any]) -> str:
    return recipe["name"]


def recipe_ingredients(recipe: dict[str, Any]) -> dict[str, Any]:
    return recipe.get("ingredients", {})


def history_preference(recipe: dict[str, Any], history: Optional[list[dict[str, Any]]] = None) -> int:
    if not history:
        return 0
    hits = [item for item in history if item.get("name") == recipe_name(recipe)]
    if not hits:
        return 0
    avg = sum(float(item.get("rating", 8)) for item in hits) / len(hits)
    return min(20, round((avg / 10) * 14 + len(hits) * 2))


def item_matches(item: str, pantry: set[str], substitutes: dict[str, list[str]]) -> bool:
    if item in pantry:
        return True
    return any(substitute in pantry for substitute in substitutes.get(item, []))


def score_recipe(
    recipe: dict[str, Any],
    pantry_items: list[str],
    history: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    pantry = set(pantry_items)
    ingredients = recipe_ingredients(recipe)
    core = ingredients.get("core", [])
    important = ingredients.get("important", [])
    substitutes = ingredients.get("substitutable", {})

    core_hit = [item for item in core if item_matches(item, pantry, substitutes)]
    important_hit = [item for item in important if item_matches(item, pantry, substitutes)]
    missing_core = [item for item in core if item not in core_hit]
    missing_important = [item for item in important if item not in important_hit]

    core_ratio = len(core_hit) / max(1, len(core))
    important_ratio = len(important_hit) / max(1, len(important))
    ingredient_match = core_ratio * 50
    support_match = important_ratio * 20
    missing_penalty = len(missing_core) * 28 + len(missing_important) * 4
    preference = history_preference(recipe, history)

    time_minutes = int(recipe.get("time_minutes", 30))
    time_match = 10 if time_minutes <= 20 else 7 if time_minutes <= 45 else 4
    identity_bonus = 15 if len(core) > 1 and not missing_core else 0
    score = max(0, min(100, round(ingredient_match + support_match + 20 + preference + time_match + identity_bonus - missing_penalty)))

    return {
        "score": score,
        "matched": core_hit + important_hit,
        "missing_core": missing_core,
        "missing_important": missing_important,
        "has_all_core": not missing_core,
    }


def recommend_recipes(
    recipes: list[dict[str, Any]],
    pantry_items: list[str],
    history: Optional[list[dict[str, Any]]] = None,
    limit: int = 10,
) -> list[dict[str, Any]]:
    ranked = [
        {
            "recipe": recipe,
            "match": score_recipe(recipe, pantry_items, history),
        }
        for recipe in recipes
    ]
    ranked = [item for item in ranked if item["match"]["matched"] and item["match"]["score"] > 0]
    ranked.sort(key=lambda item: item["match"]["score"], reverse=True)
    return ranked[:limit]


def generate_meal_combinations(
    recipes: list[dict[str, Any]],
    pantry_items: list[str],
    history: Optional[list[dict[str, Any]]] = None,
) -> list[dict[str, Any]]:
    ranked = [
        item for item in recommend_recipes(recipes, pantry_items, history, limit=len(recipes))
        if item["match"]["score"] >= 45
    ]
    mains = [item for item in ranked if "汤羹" not in item["recipe"].get("categories", [])]
    soups = [item for item in ranked if "汤羹" in item["recipe"].get("categories", [])]

    combos: list[list[dict[str, Any]]] = []
    combo_a = [*mains[:3]]
    if soups:
        combo_a.append(soups[0])
    elif len(ranked) > 3:
        combo_a.append(ranked[3])
    if combo_a:
        combos.append(combo_a)

    flavor_seen: set[str] = set()
    combo_b: list[dict[str, Any]] = []
    for item in ranked:
        flavors = item["recipe"].get("flavor_profile", [])
        key = flavors[0] if flavors else "unknown"
        if key not in flavor_seen and len(combo_b) < 4:
            combo_b.append(item)
            flavor_seen.add(key)
    if combo_b:
        combos.append(combo_b)

    return [
        {
            "name": f"方案{chr(65 + index)}",
            "recipes": [item["recipe"]["name"] for item in combo],
            "estimated_minutes": max(int(item["recipe"].get("time_minutes", 0)) for item in combo),
            "flavor_balance": sorted(set(sum((item["recipe"].get("flavor_profile", []) for item in combo), []))),
            "pantry_reuse": Counter(
                ingredient
                for item in combo
                for ingredient in item["recipe"].get("ingredients", {}).get("core", [])
                if ingredient in pantry_items
            ),
        }
        for index, combo in enumerate(combos)
    ]
