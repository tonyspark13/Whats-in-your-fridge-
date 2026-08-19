from __future__ import annotations

from .ingredient_normalizer import INGREDIENT_NORMALIZATION_RULES, normalize_ingredient, normalize_ingredient_names

INGREDIENT_ALIASES = {raw: rule[0] for raw, rule in INGREDIENT_NORMALIZATION_RULES.items()}


def normalize_ingredient_name(name: str) -> str:
    return normalize_ingredient(name).canonical


def normalize_ingredient_list(items: list[str]) -> list[str]:
    return normalize_ingredient_names(items)
