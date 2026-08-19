from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class NormalizedIngredient:
    raw: str
    canonical: str
    subtype: Optional[str]
    category: Optional[str]


INGREDIENT_NORMALIZATION_RULES: dict[str, tuple[str, Optional[str], str]] = {
    "西红柿": ("番茄", None, "蔬菜"),
    "蕃茄": ("番茄", None, "蔬菜"),
    "小青椒": ("青椒", None, "蔬菜"),
    "猪里脊肉": ("猪肉", "里脊", "肉类"),
    "猪里脊": ("猪肉", "里脊", "肉类"),
    "里脊": ("猪肉", "里脊", "肉类"),
    "猪瘦肉": ("猪肉", "瘦肉", "肉类"),
    "五花肉": ("猪肉", "五花", "肉类"),
    "猪排骨": ("猪排骨", None, "肉类"),
    "排骨": ("猪排骨", None, "肉类"),
    "猪肋排": ("猪排骨", "肋排", "肉类"),
    "猪绞肉": ("猪肉末", "肉末", "肉类"),
    "猪肉馅": ("猪肉末", "肉末", "肉类"),
    "肉末": ("猪肉末", "肉末", "肉类"),
    "牛肉卷": ("牛肉片", "肉片", "肉类"),
    "牛肉末": ("牛肉末", "肉末", "肉类"),
    "鸡胸": ("鸡胸肉", "鸡胸", "肉类"),
    "鸡胸肉": ("鸡胸肉", "鸡胸", "肉类"),
    "鸡腿": ("鸡腿肉", "鸡腿", "肉类"),
    "鸡腿肉": ("鸡腿肉", "鸡腿", "肉类"),
    "嫩豆腐": ("豆腐", "嫩豆腐", "蛋奶豆制品"),
    "北豆腐": ("豆腐", "北豆腐", "蛋奶豆制品"),
    "老豆腐": ("豆腐", "老豆腐", "蛋奶豆制品"),
    "内酯豆腐": ("豆腐", "内酯豆腐", "蛋奶豆制品"),
    "香葱": ("小葱", None, "芳香基础"),
    "生姜": ("姜", None, "芳香基础"),
    "大蒜": ("蒜", None, "芳香基础"),
    "郫县豆瓣": ("豆瓣酱", "郫县豆瓣酱", "复合调味"),
    "郫县豆瓣酱": ("豆瓣酱", "郫县豆瓣酱", "复合调味"),
    "白糖": ("糖", "白糖", "基础调味"),
    "冰糖": ("糖", "冰糖", "基础调味"),
    "红糖": ("糖", "红糖", "基础调味"),
    "水淀粉": ("淀粉", "水淀粉", "基础调味"),
    "玉米淀粉": ("淀粉", "玉米淀粉", "基础调味"),
    "土豆淀粉": ("淀粉", "土豆淀粉", "基础调味"),
}


CATEGORY_HINTS: tuple[tuple[str, str], ...] = (
    ("豆腐", "蛋奶豆制品"),
    ("猪", "肉类"),
    ("牛", "肉类"),
    ("鸡", "肉类"),
    ("醋", "液体调味"),
    ("糖", "基础调味"),
    ("淀粉", "基础调味"),
    ("酱", "复合调味"),
    ("油", "油脂"),
)


def normalize_ingredient(name: str) -> NormalizedIngredient:
    raw = name.strip()
    if not raw:
        return NormalizedIngredient(raw=name, canonical="", subtype=None, category=None)
    if raw in INGREDIENT_NORMALIZATION_RULES:
        canonical, subtype, category = INGREDIENT_NORMALIZATION_RULES[raw]
        return NormalizedIngredient(raw=raw, canonical=canonical, subtype=subtype, category=category)
    for hint, category in CATEGORY_HINTS:
        if hint in raw:
            return NormalizedIngredient(raw=raw, canonical=raw, subtype=None, category=category)
    return NormalizedIngredient(raw=raw, canonical=raw, subtype=None, category=None)


def normalize_ingredient_names(items: list[str]) -> list[str]:
    seen: set[str] = set()
    normalized: list[str] = []
    for item in items:
        canonical = normalize_ingredient(item).canonical
        if canonical and canonical not in seen:
            normalized.append(canonical)
            seen.add(canonical)
    return normalized


def find_duplicate_canonicals(items: list[str]) -> list[str]:
    seen: set[str] = set()
    duplicates: set[str] = set()
    for item in items:
        canonical = normalize_ingredient(item).canonical
        if canonical in seen:
            duplicates.add(canonical)
        elif canonical:
            seen.add(canonical)
    return sorted(duplicates)
