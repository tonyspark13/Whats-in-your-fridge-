from __future__ import annotations


SEAFOOD_TIMER_BASE = {
    "黄鱼": {"蒸": 12, "煎": 8, "红烧": 14, "煮": 8},
    "带鱼": {"蒸": 10, "煎": 7, "红烧": 12, "煮": 7},
    "鲈鱼": {"蒸": 11, "煎": 9, "红烧": 14, "煮": 8},
    "虾": {"蒸": 5, "煎": 4, "红烧": 6, "煮": 3},
    "螃蟹": {"蒸": 15, "煎": 10, "红烧": 14, "煮": 12},
    "贝类": {"蒸": 6, "煎": 5, "红烧": 7, "煮": 4},
    "海螺": {"蒸": 10, "煎": 8, "红烧": 12, "煮": 8},
}


def seafood_timer(kind: str, weight_grams: int, method: str) -> dict[str, object]:
    if kind not in SEAFOOD_TIMER_BASE:
        raise ValueError(f"Unknown seafood kind: {kind}")
    if method not in SEAFOOD_TIMER_BASE[kind]:
        raise ValueError(f"Unsupported method for {kind}: {method}")

    factor = max(0.7, min(1.7, weight_grams / 600))
    low = round(SEAFOOD_TIMER_BASE[kind][method] * factor)
    high = low + (2 if method == "蒸" else 3)
    return {
        "kind": kind,
        "weight_grams": weight_grams,
        "method": method,
        "suggested_minutes": [low, high],
        "flow": ["处理", "擦干/控水", f"{method} {low}-{high}分钟", "观察熟度", "出锅"],
    }
