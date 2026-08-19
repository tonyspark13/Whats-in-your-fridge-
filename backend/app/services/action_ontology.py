from __future__ import annotations

from collections import Counter
import math
from typing import Any


ACTION_ONTOLOGY = (
    "cut",
    "wash",
    "marinate",
    "boil",
    "steam",
    "stew",
    "braise",
    "deep_fry",
    "pan_fry",
    "stir_fry",
    "simmer",
    "mix",
    "season",
)


ACTION_KEYWORDS: dict[str, tuple[str, ...]] = {
    "cut": ("切", "切配", "改刀", "切块", "切片", "切丝"),
    "wash": ("洗", "清洗", "擦干"),
    "marinate": ("腌", "腌制", "入味", "挂浆", "静置", "浸泡"),
    "boil": ("水沸", "水开", "汆", "焯", "预煮", "煮沸"),
    "steam": ("蒸", "隔水"),
    "stew": ("炖", "炖煮"),
    "braise": ("红烧", "烧", "卤", "收汁"),
    "deep_fry": ("炸", "油温", "酥脆"),
    "pan_fry": ("煎", "平底锅", "两面"),
    "stir_fry": ("炒", "翻炒", "爆香", "煸炒", "快速翻匀"),
    "simmer": ("小火", "慢煮", "焖"),
    "mix": ("拌", "调匀", "打散", "翻匀", "搭配"),
    "season": ("调味", "调汁", "蘸汁", "淋汁", "撒葱花", "补充调味", "加入调味料"),
}


ACTION_PRIORITY = {
    "deep_fry": 100,
    "pan_fry": 95,
    "stir_fry": 90,
    "steam": 85,
    "stew": 80,
    "braise": 75,
    "boil": 70,
    "simmer": 65,
    "marinate": 60,
    "wash": 55,
    "cut": 50,
    "mix": 45,
    "season": 40,
}


def classify_action(text: str) -> dict[str, Any]:
    action = str(text or "").strip()
    matches = [
        action_type
        for action_type, keywords in ACTION_KEYWORDS.items()
        if any(keyword in action for keyword in keywords)
    ]
    matches = sorted(set(matches), key=lambda item: (-ACTION_PRIORITY[item], item))
    return {
        "action": action,
        "primary_action": matches[0] if matches else None,
        "action_types": matches,
        "matched": bool(matches),
    }


def structured_actions_from_methods(methods: Any) -> list[dict[str, Any]]:
    if not isinstance(methods, list):
        return []
    structured: list[dict[str, Any]] = []
    for index, method in enumerate(methods, start=1):
        if isinstance(method, str):
            action_text = method
            step = index
            heat = None
            duration = None
        elif isinstance(method, dict):
            action_text = str(method.get("action") or method.get("name") or method.get("title") or "").strip()
            step = method.get("step", index)
            heat = method.get("heat")
            duration = method.get("duration_minutes")
        else:
            continue
        if not action_text:
            continue
        classification = classify_action(action_text)
        structured.append(
            {
                "step": step,
                "action": action_text,
                "primary_action": classification["primary_action"],
                "action_types": classification["action_types"],
                "matched": classification["matched"],
                "heat": heat,
                "duration_minutes": duration,
            }
        )
    return structured


def summarize_action_ontology(recipes: list[dict[str, Any]]) -> dict[str, Any]:
    total_steps = 0
    action_text_counts: Counter[str] = Counter()
    primary_counts: Counter[str] = Counter()
    action_type_counts: Counter[str] = Counter()
    unmatched_steps: list[dict[str, Any]] = []
    recipe_actions: list[dict[str, Any]] = []

    for recipe in recipes:
        structured = structured_actions_from_methods(recipe.get("methods", []))
        if not structured:
            recipe_actions.append({"name": recipe.get("name", "unknown"), "structured_actions": []})
            continue
        recipe_actions.append({"name": recipe.get("name", "unknown"), "structured_actions": structured})
        for action in structured:
            total_steps += 1
            action_text_counts[action["action"]] += 1
            if action["primary_action"]:
                primary_counts[action["primary_action"]] += 1
            else:
                unmatched_steps.append(
                    {
                        "recipe_name": recipe.get("name", "unknown"),
                        "step": action["step"],
                        "action": action["action"],
                    }
                )
            action_type_counts.update(action["action_types"])

    repeated_instances = sum(count for count in action_text_counts.values() if count > 1)
    repeated_excess = sum(count - 1 for count in action_text_counts.values() if count > 1)
    matched_steps = total_steps - len(unmatched_steps)
    primary_entropy = _normalized_entropy(primary_counts)
    return {
        "schema_version": "2026-08-18.action-ontology.v2",
        "ontology": list(ACTION_ONTOLOGY),
        "total_method_steps": total_steps,
        "unique_method_texts": len(action_text_counts),
        "raw_method_repeated_instances": repeated_instances,
        "raw_method_repetition_ratio": round(repeated_instances / total_steps, 4) if total_steps else 0.0,
        "raw_method_duplicate_excess": repeated_excess,
        "raw_method_duplicate_excess_ratio": round(repeated_excess / total_steps, 4) if total_steps else 0.0,
        "structured_action_mapping": {
            "matched_steps": matched_steps,
            "unmatched_steps": len(unmatched_steps),
            "coverage_percentage": round(matched_steps / total_steps * 100, 2) if total_steps else 0.0,
        },
        "action_type_coverage": {
            "covered_types": sorted(action_type_counts),
            "covered_count": len(action_type_counts),
            "ontology_count": len(ACTION_ONTOLOGY),
            "coverage_percentage": round(len(action_type_counts) / len(ACTION_ONTOLOGY) * 100, 2),
        },
        "primary_action_distribution": [
            {"action_type": action_type, "count": count}
            for action_type, count in primary_counts.most_common()
        ],
        "action_type_distribution": [
            {"action_type": action_type, "count": count}
            for action_type, count in action_type_counts.most_common()
        ],
        "action_diversity": {
            "distinct_primary_action_types": len(primary_counts),
            "distinct_action_signatures": len(
                {tuple(action["action_types"]) for item in recipe_actions for action in item["structured_actions"] if action["action_types"]}
            ),
            "normalized_primary_action_entropy": primary_entropy,
        },
        "high_frequency_method_texts": [
            {"action": action, "count": count, "ratio": round(count / total_steps, 4)}
            for action, count in action_text_counts.most_common(20)
        ],
        "unmatched_method_steps": unmatched_steps,
        "recipes": recipe_actions,
    }


def _normalized_entropy(counts: Counter[str]) -> float:
    total = sum(counts.values())
    if total == 0 or len(counts) <= 1:
        return 0.0
    entropy = -sum((count / total) * math.log2(count / total) for count in counts.values())
    return round(entropy / math.log2(len(counts)), 4)
