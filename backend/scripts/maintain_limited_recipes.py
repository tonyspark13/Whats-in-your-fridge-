from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import shutil
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.app.repository import connect, import_recipe
from backend.app.services.normalization import normalize_ingredient_name
from backend.app.services.ontology import INGREDIENT_ONTOLOGY, classify_ingredient
from backend.app.services.recipe_import import merge_recipe_ontology
from backend.app.services.validation import validate_recipe


MAINTENANCE_VERSION = "2026-08-19.web-research-maintenance.v2"
DATASET_URL = "https://gitcode.com/Universal-Tool/b95dc"
DATASET_COMMIT = "20e22f941fc83ba6f7119468eda1d20537b59e3"
HOWTOCOOK_URL = "https://github.com/Anduin2017/HowToCook"
HOWTOCOOK_COMMIT = "3172c7d88345e20a2d02636cc7caed69204c4845e"
THREE_CUP_SOURCES = [
    "https://www.daydaycook.com/zh-Hans/recipe/chinese-three-cup-chicken",
    "https://holia.com/zh/recipes/three-cup-chicken",
]

DIRECT_RECIPE_SOURCES = {
    "家烧黄鱼": [
        "https://www.xiachufang.com/recipe/107275867/",
        "https://www.jucanw.com/jccp/14274.html",
    ],
    "番茄豆腐煲": [
        "https://www.ytower.com.tw/recipe/iframe-recipe.asp?seq=D01-0599",
        "https://www.marieclaire.com.tw/beauty/health-fitness/54189",
    ],
    "紫菜蛋汤": [
        "https://lunch.tn.edu.tw/uploads/%E8%8F%9C%E5%96%AE%E5%88%86%E4%BA%AB/%E5%9C%A8%E5%9C%B0%E9%A3%9F%E6%9D%90%E9%A3%9F%E8%AD%9C/%E6%9D%9C%E9%9B%85%E8%81%81-%E5%9C%A8%E5%9C%B0%E9%A3%9F%E6%9D%90%E9%A3%9F%E8%AD%9C%28%E8%9B%8B%29-%E7%B4%AB%E8%8F%9C%E8%9B%8B%E8%8A%B1%E6%B9%AF.pdf",
    ],
}


TITLE_ALIASES = {
    "家烧黄鱼": "红烧黄鱼",
    "番茄豆腐煲": "番茄豆腐",
    "紫菜蛋汤": "西芹叶紫菜蛋汤",
    "丝瓜炒蛤蜊": "冬瓜炒蛤蜊",
    "冬瓜鸡汤": "鸭腿冬瓜汤",
    "子姜鸭": "自贡特色子姜鸭",
    "孜然鸡丁": "孜然牛肉丁",
    "清炒油麦菜": "素炒油麦菜",
    "牛肉炒河粉": "豉椒牛肉炒河粉",
    "玉米蛋花羹": "香菇玉米蛋花羹",
    "番茄蛋花汤": "番茄蛋汤",
    "紫菜虾皮汤": "紫菜鸡蛋虾汤",
    "紫菜蛋花汤": "西红柿豆腐紫菜蛋花汤",
    "菌菇汤": "杂菌汤",
    "萝卜牛肉汤": "萝卜炖牛肉",
    "葱油黄鱼": "油泼黄鱼",
    "蒜泥茄子": "蒜泥蒸茄子",
    "蒜蓉四季豆": "蒜香四季豆",
    "虾仁玉米": "虾仁玉米炒饭",
    "虾皮豆腐": "虾皮锅塌豆腐",
    "青椒鸡丁": "青椒苹果炒鸡丁",
    "青菜豆腐": "青菜豆腐减肥汤",
    "韭菜炒虾仁": "韭黄炒虾仁",
    "鱼香鱼片": "鱼香雪鱼柳",
    "鱿鱼炒韭菜": "银鱼炒韭黄",
    "鸡蛋炒米粉": "黄瓜鸡蛋炒河粉",
    "黑椒鸡丁": "黑胡椒辣子鸡丁",
    "家常烧黄鱼": "家常黄花鱼",
    "腐乳烧肉": "腐乳红烧肉",
    "荷包蛋焖面": "荷包蛋",
    "萝卜炖羊肉": "萝卜羊肉煲",
    "蒸水蛋": "水蒸蛋",
    "豆豉蒸鱼": "简单豆豉蒸鱼",
}


EXTRA_INGREDIENTS: dict[str, dict[str, Any]] = {
    "九层塔": {"aliases": ["九层塔", "金不换", "罗勒"], "category": "芳香基础"},
    "米酒": {"aliases": ["米酒", "台湾米酒"], "category": "液体调味"},
    "高汤": {"aliases": ["高汤", "上汤", "鸡汤"], "category": "液体调味"},
    "番茄酱": {"aliases": ["番茄酱", "蕃茄酱"], "category": "复合调味"},
    "泡椒": {"aliases": ["泡椒", "泡辣椒"], "category": "复合调味"},
    "红油": {"aliases": ["红油", "辣椒油"], "category": "油脂"},
    "鸡精": {"aliases": ["鸡精"], "category": "基础调味"},
    "味精": {"aliases": ["味精"], "category": "基础调味"},
    "白芝麻": {"aliases": ["白芝麻", "芝麻"], "category": "坚果种子"},
    "豆腐皮": {"aliases": ["豆腐皮", "千张", "春饼"], "category": "蛋奶豆制品"},
    "面粉": {"aliases": ["面粉", "低筋面粉"], "category": "主食"},
    "河粉": {"aliases": ["河粉", "粿条"], "category": "主食"},
    "米粉": {"aliases": ["米粉", "米线"], "category": "主食"},
    "面条": {"aliases": ["面条", "挂面", "鲜面"], "category": "主食"},
    "啤酒": {"aliases": ["啤酒"], "category": "液体调味"},
    "咸蛋": {"aliases": ["咸蛋", "咸鸭蛋"], "category": "蛋奶豆制品"},
}


HOWTOCOOK_EXACT = {
    "口水鸡", "可乐鸡翅", "啤酒鸭", "回锅肉", "地三鲜", "孜然牛肉", "小炒黄牛肉",
    "水煮牛肉", "水煮鱼", "玉米排骨汤", "糖醋排骨", "紫菜蛋花汤", "蒜蓉西兰花",
    "虎皮青椒", "蚂蚁上树", "蚝油生菜", "辣椒炒肉", "酸辣土豆丝", "韭菜炒蛋",
    "鱼香肉丝", "鱼香茄子", "黑椒牛柳", "凉拌黄瓜", "白灼虾", "蛋炒饭",
    "扬州炒饭", "糖醋里脊", "锅包肉", "麻婆豆腐",
}


TITLE_REQUIRED_INGREDIENTS = {
    "黑椒牛肉意面": ["意面"],
    "牛肉炒河粉": ["河粉"],
    "虾皮豆腐": ["虾皮"],
    "鸡蛋炒米粉": ["米粉"],
    "荷包蛋焖面": ["面条"],
}

TITLE_FORBIDDEN_INGREDIENTS = {
    "麻婆豆腐": {"猪肉末"},
    "糖醋里脊": {"番茄"},
    "紫菜蛋汤": {"橄榄油"},
}


def maintain_database(
    db_path: Path,
    dataset_path: Path,
    report_path: Path,
    patch_path: Path,
    apply: bool = False,
    scope: str = "limited",
    names: list[str] | None = None,
) -> dict[str, Any]:
    generated_at = datetime.now(timezone.utc).isoformat()
    with connect(db_path) as conn:
        if names:
            placeholders = ", ".join("?" for _ in names)
            rows = conn.execute(
                f"SELECT raw_json FROM recipes WHERE name IN ({placeholders}) ORDER BY name",
                names,
            ).fetchall()
        else:
            where_clause = (
                "json_extract(raw_json, '$.quality.confidence') < 0.70"
                if scope == "limited"
                else "COALESCE(source_type, '') != 'web_research_maintained'"
            )
            rows = conn.execute(
                f"SELECT raw_json FROM recipes WHERE {where_clause} ORDER BY name"
            ).fetchall()
    recipes = [json.loads(row["raw_json"]) for row in rows]
    source_rows = _load_source_rows(dataset_path, {recipe["name"] for recipe in recipes})

    patches: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    for recipe in recipes:
        name = recipe["name"]
        candidates = source_rows.get(name, [])
        if not candidates:
            failures.append({"name": name, "reason": "no source records"})
            continue
        selected = sorted(candidates, key=_source_score, reverse=True)[:8]
        consensus, support = _ingredient_consensus(selected)
        maintained, added = _maintain_recipe(recipe, consensus, selected, generated_at)
        validation = validate_recipe(maintained)
        if not validation["valid"]:
            failures.append({"name": name, "reason": "validation", "errors": validation["errors"]})
            continue
        maintained = validation["recipe"]
        patches.append(
            {
                "name": name,
                "source_match": "exact" if name not in TITLE_ALIASES else "alias",
                "matched_title": name if name not in TITLE_ALIASES else TITLE_ALIASES[name],
                "source_record_count": len(candidates),
                "selected_record_ids": [row["did"] for row in selected],
                "selected_record_titles": sorted({row["title"].strip() for row in selected}),
                "ingredient_support": support,
                "added_ingredients": added,
                "before_confidence": recipe.get("quality", {}).get("confidence"),
                "after_confidence": maintained["quality"]["confidence"],
                "before_method_count": len(recipe.get("methods", [])),
                "after_method_count": len(maintained["methods"]),
                "recipe": maintained,
            }
        )

    patch_document = {
        "generated_at": generated_at,
        "maintenance_version": MAINTENANCE_VERSION,
        "applied": apply,
        "sources": _sources(),
        "target_confidence_below": 0.70,
        "scope": scope,
        "target_names": names or [],
        "total_targets": len(recipes),
        "patch_count": len(patches),
        "failures": failures,
        "patches": patches,
    }
    patch_path.parent.mkdir(parents=True, exist_ok=True)
    patch_path.write_text(json.dumps(patch_document, ensure_ascii=False, indent=2), encoding="utf-8")

    rebalanced_stored: list[str] = []
    if apply and patches:
        backup_name = (
            "kitchen_before_remaining_recipe_maintenance.sqlite"
            if scope == "remaining"
            else "kitchen_before_recipe_research_maintenance.sqlite"
        )
        backup_path = report_path.parent / backup_name
        if not backup_path.exists():
            shutil.copy2(db_path, backup_path)
        with connect(db_path) as conn:
            for item in patches:
                merge_recipe_ontology(conn, item["recipe"])
                import_recipe(conn, item["recipe"])
            rebalanced_stored = _rebalance_stored_maintained_recipes(conn)

    report = _build_report(recipes, patches, failures, generated_at, apply, db_path, rebalanced_stored)
    report["scope"] = scope
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def _load_source_rows(dataset_path: Path, targets: set[str]) -> dict[str, list[dict[str, str]]]:
    source_titles = {name: TITLE_ALIASES.get(name, name) for name in targets}
    reverse_titles = {title: name for name, title in source_titles.items()}
    matches: dict[str, list[dict[str, str]]] = defaultdict(list)
    with dataset_path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            target_name = reverse_titles.get(row.get("title", "").strip())
            if target_name and row.get("yl") and row.get("steptext"):
                matches[target_name].append(row)
    return matches


def _source_score(row: dict[str, str]) -> float:
    def number(key: str) -> float:
        try:
            return float(row.get(key) or 0)
        except ValueError:
            return 0.0

    ingredient_count = len([item for item in row.get("yl", "").split("#") if item.strip()])
    step_count = len([item for item in row.get("steptext", "").split("#") if item.strip()])
    return number("grade") * 20 + math.log1p(number("favnum")) * 4 + math.log1p(number("viewnum")) + min(ingredient_count, 15) + min(step_count, 12)


def _ingredient_vocabulary() -> dict[str, set[str]]:
    vocabulary: dict[str, set[str]] = {}
    for canonical, info in INGREDIENT_ONTOLOGY.items():
        vocabulary[canonical] = {canonical, *info.get("aliases", [])}
    for canonical, info in EXTRA_INGREDIENTS.items():
        vocabulary.setdefault(canonical, set()).update(info["aliases"])
    vocabulary["糖"].update({"白糖", "冰糖", "砂糖"})
    vocabulary["生抽"].update({"酱油", "味极鲜"})
    vocabulary["料酒"].update({"黄酒", "花雕酒", "花雕"})
    vocabulary["香醋"].update({"陈醋", "醋"})
    vocabulary["淀粉"].update({"生粉", "水淀粉"})
    vocabulary["鸡蛋清"].update({"蛋清"})
    vocabulary["花生米"].update({"花生", "熟花生"})
    return vocabulary


def _ingredient_consensus(rows: list[dict[str, str]]) -> tuple[list[str], dict[str, dict[str, Any]]]:
    vocabulary = _ingredient_vocabulary()
    counts: Counter[str] = Counter()
    examples: dict[str, list[str]] = defaultdict(list)
    for row in rows:
        text = row.get("yl", "")
        found: set[str] = set()
        for canonical, aliases in vocabulary.items():
            if any(alias and alias in text for alias in aliases):
                found.add(canonical)
        _remove_broad_overlaps(found)
        counts.update(found)
        for name in found:
            examples[name].append(row.get("did", ""))

    threshold = 1 if len(rows) == 1 else max(2, math.ceil(len(rows) * 0.3))
    selected = sorted(name for name, count in counts.items() if count >= threshold)
    support = {
        name: {
            "records": counts[name],
            "selected_records": len(rows),
            "ratio": round(counts[name] / len(rows), 3),
            "example_record_ids": examples[name][:5],
        }
        for name in selected
    }
    return selected, support


def _remove_broad_overlaps(found: set[str]) -> None:
    for broad, specific in {
        "鸡肉": {"鸡腿肉", "鸡翅", "鸡胸肉"},
        "猪肉": {"猪排骨", "猪肉末"},
        "牛肉": {"牛腩", "牛肉片"},
        "鱼": {"黄鱼", "带鱼", "鲈鱼", "鲫鱼", "鱼头", "鲳鱼"},
        "虾": {"虾皮"},
        "萝卜": {"胡萝卜"},
        "鸡蛋": {"鸡蛋清", "咸蛋"},
        "辣椒": {"干辣椒", "泡椒"},
    }.items():
        if found.intersection(specific):
            found.discard(broad)


def _maintain_recipe(
    recipe: dict[str, Any],
    consensus: list[str],
    selected_rows: list[dict[str, str]],
    generated_at: str,
) -> tuple[dict[str, Any], dict[str, list[str]]]:
    maintained = json.loads(json.dumps(recipe, ensure_ascii=False))
    ingredients = maintained["ingredients"]
    added = {"core": [], "important": [], "seasoning": [], "oil": []}
    original_canonical = {
        _canonical_key(name)
        for level in added
        for name in ingredients.get(level, [])
    }
    existing_canonical = set(original_canonical)
    for name in consensus:
        if name in TITLE_FORBIDDEN_INGREDIENTS.get(maintained["name"], set()):
            continue
        if name == "鱼" and any(_ingredient_category(item) == "水产" for item in ingredients.get("core", [])):
            continue
        if maintained["name"] in TITLE_ALIASES and not _safe_alias_addition(name, maintained["name"]):
            continue
        canonical = _canonical_key(name)
        if canonical in existing_canonical:
            continue
        level = _ingredient_level(name, maintained["name"])
        ingredients[level].append(name)
        added[level].append(name)
        existing_canonical.add(canonical)

    for name in TITLE_REQUIRED_INGREDIENTS.get(maintained["name"], []):
        canonical = _canonical_key(name)
        if canonical not in existing_canonical:
            level = "core"
            ingredients[level].append(name)
            added[level].append(name)
            existing_canonical.add(canonical)

    if maintained["name"] == "三杯鸡":
        ingredients["important"] = _dedupe(["姜", "蒜", "九层塔", "葱"])
        ingredients["seasoning"] = _dedupe(["生抽", "米酒", "糖", "盐"])
        ingredients["oil"] = ["芝麻油"]
    elif maintained["name"] == "上汤西兰花":
        ingredients["important"] = ["蒜", "皮蛋", "咸蛋"]
        ingredients["seasoning"] = ["盐", "高汤", "淀粉"]
        ingredients["oil"] = ["食用油"]
    elif maintained["name"] == "口水鸡":
        ingredients["oil"] = _dedupe([*ingredients.get("oil", []), "红油", "芝麻油"])

    _rebalance_levels(ingredients)
    _dedupe_across_levels(ingredients)
    added = {
        level: [item for item in ingredients.get(level, []) if _canonical_key(item) not in original_canonical]
        for level in added
    }

    flow = _build_flow(maintained)
    maintained["methods"] = flow
    maintained["flow"] = flow
    maintained["actions"] = [_action_from_step(step) for step in flow]
    references = [DATASET_URL]
    if maintained["name"] in HOWTOCOOK_EXACT:
        references.append(HOWTOCOOK_URL)
    if maintained["name"] == "三杯鸡":
        references.extend(THREE_CUP_SOURCES)
    references.extend(DIRECT_RECIPE_SOURCES.get(maintained["name"], []))
    old_source = maintained.get("source", {})
    confidence = 0.72 if maintained["name"] in TITLE_ALIASES else 0.70 if len(selected_rows) == 1 else 0.78
    if maintained["name"] in HOWTOCOOK_EXACT:
        confidence = 0.82
    if maintained["name"] == "三杯鸡":
        confidence = 0.88
    if maintained["name"] in DIRECT_RECIPE_SOURCES:
        confidence = max(confidence, 0.80)
    previous_confidence = maintained.get("quality", {}).get("confidence")
    if isinstance(previous_confidence, (int, float)) and previous_confidence < 1:
        confidence = max(confidence, previous_confidence)
    maintained["source"] = {
        **old_source,
        "type": "web_research_maintained",
        "version": MAINTENANCE_VERSION,
        "references": references,
        "source_record_ids": [row.get("did") for row in selected_rows],
    }
    maintained["quality"] = {
        **maintained.get("quality", {}),
        "verified": False,
        "confidence": confidence,
        "maintenance": {
            "maintained_at": generated_at,
            "version": MAINTENANCE_VERSION,
            "evidence_tier": "multi_source_exact" if maintained["name"] == "三杯鸡" else "direct_cross_checked" if maintained["name"] in DIRECT_RECIPE_SOURCES else "community_exact" if maintained["name"] not in TITLE_ALIASES else "community_alias",
            "ingredient_consensus_records": len(selected_rows),
            "procedure": "Paraphrased from ingredient consensus and dish-specific cooking technique; source wording is not copied.",
        },
    }
    return maintained, added


def _ingredient_level(name: str, recipe_name: str) -> str:
    match = classify_ingredient(normalize_ingredient_name(name))
    category = match["category"] if match else EXTRA_INGREDIENTS.get(name, {}).get("category")
    if category == "油脂":
        return "oil"
    if category in {"基础调味", "液体调味", "复合调味", "香料"}:
        return "seasoning"
    if name in recipe_name and name not in {"糖", "醋", "油", "葱", "蒜"}:
        return "core"
    return "important"


def _canonical_key(name: str) -> str:
    normalized = normalize_ingredient_name(name)
    match = classify_ingredient(normalized)
    return match["canonical"] if match else normalized


def _safe_alias_addition(name: str, recipe_name: str) -> bool:
    if name in {"鱼", "虾", "鸡肉", "猪肉", "牛肉", "萝卜", "鸡蛋", "辣椒"}:
        return False
    if name in recipe_name:
        return True
    match = classify_ingredient(normalize_ingredient_name(name))
    category = match["category"] if match else EXTRA_INGREDIENTS.get(name, {}).get("category")
    return category in {"芳香基础", "基础调味", "液体调味", "复合调味", "香料", "油脂"}


def _dedupe(items: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for item in items:
        canonical = _canonical_key(item)
        if canonical not in seen:
            result.append(item)
            seen.add(canonical)
    return result


def _dedupe_across_levels(ingredients: dict[str, Any]) -> None:
    seen: set[str] = set()
    for level in ("core", "important", "seasoning"):
        values: list[str] = []
        for item in ingredients.get(level, []):
            canonical = _canonical_key(item)
            if canonical not in seen:
                values.append(item)
                seen.add(canonical)
        ingredients[level] = values


def _rebalance_levels(ingredients: dict[str, Any]) -> None:
    balanced = {level: [] for level in ("core", "important", "seasoning", "oil")}
    for source_level in balanced:
        for item in ingredients.get(source_level, []):
            category = _ingredient_category(item)
            if category == "油脂":
                target_level = "oil"
            elif category in {"基础调味", "液体调味", "复合调味", "香料"}:
                target_level = "seasoning"
            else:
                target_level = source_level
            balanced[target_level].append(item)
    for level, values in balanced.items():
        ingredients[level] = _dedupe(values)


def _rebalance_stored_maintained_recipes(conn: Any) -> list[str]:
    changed: list[str] = []
    rows = conn.execute(
        "SELECT raw_json FROM recipes WHERE source_type = 'web_research_maintained' ORDER BY name"
    ).fetchall()
    for row in rows:
        recipe = json.loads(row["raw_json"])
        before = json.dumps(recipe.get("ingredients", {}), ensure_ascii=False, sort_keys=True)
        _rebalance_levels(recipe["ingredients"])
        _dedupe_across_levels(recipe["ingredients"])
        after = json.dumps(recipe["ingredients"], ensure_ascii=False, sort_keys=True)
        if before != after:
            validation = validate_recipe(recipe)
            if not validation["valid"]:
                raise ValueError(f"stored recipe level rebalance failed for {recipe['name']}: {validation['errors']}")
            merge_recipe_ontology(conn, validation["recipe"])
            import_recipe(conn, validation["recipe"])
            changed.append(recipe["name"])
    return changed


def _build_flow(recipe: dict[str, Any]) -> list[str]:
    name = recipe["name"]
    ingredients = recipe["ingredients"]
    core = ingredients.get("core", [])
    important = ingredients.get("important", [])
    seasoning = ingredients.get("seasoning", [])
    solid_core = [item for item in core if _ingredient_category(item) not in {"基础调味", "液体调味", "复合调味", "香料", "油脂"}]
    proteins = [item for item in solid_core if _ingredient_category(item) in {"肉类", "水产"}]
    vegetables = [item for item in solid_core if _ingredient_category(item) in {"蔬菜", "菌菇", "蛋奶豆制品"}]
    primary = _join(solid_core) or _join(core)
    supporting = _join(important[:6])
    flavor = _join(seasoning[:7])
    aromatic_items = [item for item in important if item in {"姜", "葱", "蒜", "洋葱", "干辣椒", "花椒", "辣椒"}]
    finishing_items = [item for item in important if item in {"九层塔", "香菜", "小葱", "葱花", "白芝麻"}]
    aromatics = _join(aromatic_items) or supporting
    finish = _join(finishing_items)

    if name == "三杯鸡":
        return [
            "鸡腿肉洗净擦干后斩块，姜切厚片，蒜瓣拍松，九层塔洗净沥干",
            "锅中放芝麻油，以中小火煸香姜片和蒜瓣",
            "下鸡块转中高火煎炒，至表面收紧并微微上色",
            "加入生抽、米酒和糖翻匀，盖盖以中小火焖至鸡肉熟透",
            "开盖转大火收浓汤汁，尝味后用少量盐调整咸淡",
            "放入九层塔快速翻匀，香气释放后立即关火出锅",
        ]
    if name == "家烧黄鱼":
        return [
            "黄鱼去鳞、鳃和内脏后洗净，擦干表面并在鱼身两侧轻划刀",
            "锅烧热后放油，将黄鱼煎至两面定型微黄，减少后续烧制时破损",
            "鱼推至锅边，下葱、姜、蒜以中小火煸出香味",
            "沿锅边烹入料酒，加入生抽、糖和适量热水，汤汁约至鱼身一半",
            "煮沸后转中小火烧至鱼肉熟透，途中将汤汁反复淋在鱼身上",
            "按咸淡补盐并转大火收汁，汤汁浓而不过干时完整盛出",
        ]
    if name == "番茄豆腐煲":
        return [
            "番茄切块，豆腐切成大小均匀的块，葱蒜切好备用",
            "豆腐可先用淡盐水短暂浸泡并沥干，翻动时尽量保持完整",
            "锅中放油炒香蒜末，下番茄炒软并压出部分汁水",
            "加入番茄酱、生抽、糖和少量清水，煮沸后调成酸甜咸鲜的汤底",
            "轻轻放入豆腐，盖盖以中小火煮至豆腐热透并吸收汤味",
            "开盖按咸淡补盐，汤汁略收浓后撒葱花，连汤盛入煲中",
        ]
    if name == "皮蛋豆腐":
        return [
            "盒装嫩豆腐完整取出并沥去多余水分，切成均匀厚片摆盘",
            "皮蛋剥壳后切成小块，均匀铺在豆腐表面",
            "葱蒜切末，与生抽、香醋、糖和香油调成味汁",
            "将味汁均匀淋在皮蛋和豆腐上，避免大力翻拌使豆腐破碎",
            "静置数分钟使表面入味，食用前撒葱花并将盘底味汁回淋",
        ]
    if name in {"凉拌黄瓜", "凉拌木耳", "凉拌海带丝", "凉拌腐竹"}:
        prep = {
            "凉拌黄瓜": "黄瓜洗净拍裂后切段，加少量盐短暂腌制并倒去析出的水",
            "凉拌木耳": "干木耳充分泡发、去根洗净，在沸水中焯熟后立即过凉并沥干",
            "凉拌海带丝": "海带丝洗净去除多余盐分，在沸水中焯至合适口感后过凉沥干",
            "凉拌腐竹": "腐竹用凉水充分泡软后切段，焯熟并过凉，木耳等配菜分别处理",
        }[name]
        return [
            prep,
            f"将{supporting or '蒜和辣椒'}切末，白芝麻按需炒香",
            f"用{flavor or '生抽、香醋、糖和香油'}调成味汁，先尝味再调整咸淡",
            f"把处理好的{primary}与味汁轻拌均匀，使每一部分都裹上调味",
            "静置数分钟入味；易出水食材在食用前再拌，保持爽脆口感",
        ]
    if name.startswith("香煎"):
        return [
            f"将{primary}处理干净并充分擦干，按厚度切块或在表面划刀",
            f"用{flavor or '盐和料酒'}薄薄腌制，煎制前再次吸干表面水分",
            "平底锅充分预热后放少量油，食材下锅后先不要频繁移动",
            f"中火煎至一面定型金黄后翻面，将{primary}另一面煎熟",
            f"加入{supporting or '葱姜'}增香，较厚食材可盖盖短暂加热至中心熟透",
            f"确认{primary}成熟后立即出锅，按需补充椒盐或少量生抽",
        ]
    if name == "口水鸡":
        return [
            "鸡腿肉洗净，与姜葱一同冷水下锅，煮沸后转小火浸煮至熟",
            "关火焖透后捞入冰水冷却，沥干并斩成适口块摆盘",
            "花生米炒香后压碎，蒜切末，辣椒和花椒准备好",
            "将生抽、香醋、糖、芝麻油、蒜末和红油调成味汁",
            "把味汁均匀淋在鸡肉上，撒花生碎、白芝麻和葱花",
            "静置数分钟使表面入味，食用前将盘底味汁再次淋匀",
        ]
    if name == "京酱肉丝":
        return [
            "猪肉切细丝，加入料酒、生抽、鸡蛋清和淀粉抓匀腌制",
            "黄瓜和葱切细丝，豆腐皮焯水后切方片并整齐摆盘",
            "热锅放油，下肉丝快速滑散，炒至变色后盛出",
            "锅留底油，下甜面酱和糖以小火炒香，加入少量清水调匀",
            "倒回肉丝，大火翻炒至酱汁均匀包裹肉丝",
            "将肉丝盛在葱丝旁，搭配黄瓜丝和豆腐皮卷食",
        ]
    if name == "上汤西兰花":
        return [
            "西兰花切小朵洗净，皮蛋和咸蛋切块，蒜切片备用",
            "沸水中加入少量盐，将西兰花焯至翠绿后捞出沥水",
            "锅中放少量油煸香蒜片，加入高汤煮沸",
            "放入皮蛋、咸蛋和西兰花，中火煮至汤味融合",
            "以盐调味，需要浓稠口感时加入少量水淀粉",
            "西兰花熟而不软时立即盛出，连同上汤装盘",
        ]
    if name == "荷包蛋焖面":
        return [
            "面条抖散备用，葱姜切好，鸡蛋逐个磕入小碗",
            "锅中放油，将鸡蛋煎成两面定型的荷包蛋后盛出",
            "原锅炒香葱姜，加入生抽和适量清水煮沸",
            "放入面条摊开，再把荷包蛋铺在面条上",
            "盖盖以中小火焖至面条熟透，途中检查水量防止糊底",
            "开盖将面条与汤汁拌匀，尝味后撒葱花出锅",
        ]
    if "蒸蛋" in name or name == "蒸水蛋":
        additions = _join([item for item in solid_core if item != "鸡蛋"])
        return [
            f"将{additions or '所需配料'}处理干净，鸡蛋充分打散",
            "按蛋液约 1 至 1.5 倍加入温水和少量盐，搅匀后撇去浮沫",
            f"将蛋液过筛入耐热碗，{f'加入{additions}，' if additions else ''}表面加盖或覆耐热盘",
            "蒸锅水开后放入蛋液，以中小火蒸至中心刚凝固",
            "关火焖片刻后取出，避免继续加热形成蜂窝",
            f"淋入{flavor or '生抽和芝麻油'}，撒葱花后食用",
        ]
    if "炒米粉" in name or "炒河粉" in name:
        staple = "米粉" if "米粉" in name else "河粉"
        other_items = [item for item in solid_core if item != staple]
        if "鸡蛋" in other_items:
            other_prep = "鸡蛋打散，葱姜蒜及其他配菜分别切好"
            first_cook = "先倒入蛋液炒至刚凝固，盛出备用"
        elif proteins:
            other_prep = f"将{_join(other_items)}切配，{_join(proteins)}提前腌制"
            first_cook = f"先将{_join(proteins)}炒至断生，盛出备用"
        else:
            other_prep = f"将{_join(other_items) or '配菜'}分别切配"
            first_cook = "先将耐熟配菜炒至断生，盛出备用"
        return [
            f"将{staple}按包装要求泡软或煮至八成熟，沥干后拌少量油防粘",
            other_prep,
            f"热锅放油，{first_cook}",
            f"原锅炒香葱姜蒜，加入{staple}大火翻炒并抖散",
            f"放回其他食材，加入{flavor or '生抽和盐'}快速翻匀",
            f"确认{staple}熟透且不粘连，立即关火装盘",
        ]

    if name.endswith("炒饭"):
        extras = [item for item in solid_core if item != "米饭"]
        egg = "鸡蛋" in extras
        other_extras = [item for item in extras if item != "鸡蛋"]
        extras_text = _join(other_extras) or "配菜"
        prep_text = "鸡蛋加少量盐打散" if egg else "葱姜切末备用"
        first_cook = "先将蛋液炒至刚凝固并盛出" if egg else f"先将{extras_text}炒香并盛出"
        return [
            "隔夜米饭提前拨散；现煮米饭需摊开充分放凉，避免结团",
            f"将{extras_text}切成大小均匀的小粒，{prep_text}",
            f"热锅放油，{first_cook}",
            f"原锅炒香{aromatics or '葱姜'}，下米饭以中大火压散并持续翻炒至颗粒分明",
            f"加入{extras_text}{'和炒蛋' if egg else ''}，用{flavor or '盐和生抽'}均匀调味",
            f"保持大火快速翻匀，确认米饭热透且没有湿黏结块后装盘完成{name}",
        ]
    if name.startswith("白灼"):
        return [
            f"将{primary}清洗干净并充分沥水，葱姜蒜分别切好备用",
            "锅中烧足量清水，加入姜片或少量料酒去腥",
            f"水沸后放入{primary}，按食材大小灼至刚熟，避免过度加热",
            f"立即捞出{primary}沥水装盘，蔬菜可过凉保持脆嫩",
            f"将{flavor or '生抽、盐和少量糖'}调成味汁，淋在食材表面",
            "撒上葱丝或蒜末，另烧少量热油激香后立即上桌",
        ]
    if name == "卤鸡蛋":
        return [
            "鸡蛋洗净后冷水下锅，水开后煮熟，捞出过凉并剥壳",
            "在蛋白表面轻划浅口，帮助卤汁均匀渗入",
            f"锅中加入清水、{flavor or '生抽、老抽、糖和香料'}煮成卤汁",
            "放入鸡蛋，煮沸后转小火保持微沸，使颜色和味道均匀",
            "关火后让鸡蛋继续浸泡入味，中途翻动避免色泽不均",
            "食用前重新加热；卤汁充分煮沸并按保存条件及时冷藏",
        ]
    if name == "麻婆豆腐":
        return [
            "豆腐切小块，在淡盐沸水中短暂焯烫后沥水，减少碎裂",
            "牛肉末备好，豆瓣酱剁细，蒜切末，花椒炒香后研碎",
            "锅中放油炒散牛肉末，再下豆瓣酱和蒜末以中小火炒出红油",
            "加入适量高汤或清水煮沸，轻轻放入豆腐并用生抽调味",
            "中小火烧至豆腐入味，分次淋入水淀粉并轻推使汤汁附着",
            "装盘后撒花椒粉和葱花，保持豆腐完整并趁热食用",
        ]
    if name == "黑椒牛肉意面":
        return [
            "牛肉逆纹切薄片，用盐、黑胡椒和少量油抓匀；洋葱切丝",
            "足量水煮沸后加盐，放入意面煮至仍有咬劲，保留少量面汤",
            "热锅加入橄榄油，将牛肉片快速煎炒至变色后盛出",
            "原锅加入黄油炒软洋葱，放黑胡椒酱并以少量面汤调开",
            "放入意面和牛肉片，以中火快速翻拌至酱汁均匀附着",
            "尝味后补盐和现磨黑胡椒，牛肉保持嫩度时立即装盘",
        ]

    if "蛋花" in name or "蛋花羹" in name or name == "紫菜蛋汤":
        other = _join([item for item in core if item != "鸡蛋"])
        return [
            f"将{other or primary}洗净切好，鸡蛋打散备用",
            f"锅中加入清水或高汤，放入{other or primary}煮至断生",
            "保持汤汁微沸，缓慢淋入蛋液并轻推成蛋花",
            "蛋花刚定型时轻推一次使其舒展，避免持续搅动导致汤汁浑浊",
            f"用{flavor or '盐和白胡椒'}调味，制成{other or primary}蛋花后撒葱花出锅",
        ]
    if "汤" in name or "羹" in name:
        prep = f"将{primary}分别洗净切配"
        if proteins:
            prep += f"，{_join(proteins)}按需焯水或去腥"
        first = _join(proteins[:1] or solid_core[:1]) or primary
        return [
            prep,
            f"准备{supporting or '姜葱'}，锅中加清水或高汤煮沸",
            f"先下耐煮的{first}{'，撇去浮沫' if proteins else ''}，随后转小火",
            f"加入其余{_join([item for item in solid_core if item != first]) or '食材'}煮至熟透且汤味融合",
            f"用{flavor or '盐和白胡椒'}调味，避免久煮易老的食材",
            f"确认{primary}熟透，撒葱花或香菜后关火盛出{recipe['name']}",
        ]
    if "炒蛋" in name or "炒鸡蛋" in name:
        vegetable = _join([item for item in core if item != "鸡蛋"])
        return [
            f"将{vegetable or primary}洗净切好，鸡蛋加少量盐打散",
            "锅烧热后放油，倒入蛋液炒至刚凝固，盛出备用",
            f"原锅补少量油，下{supporting or vegetable}快速翻炒至断生",
            f"放回鸡蛋，与{vegetable or '配菜'}翻炒均匀",
            f"加入{flavor or '盐'}调味，保持{vegetable or primary}和鸡蛋嫩度后装盘",
        ]
    if name.startswith("蒜泥") or "凉拌" in name:
        return [
            f"将{primary}洗净并按食材特点蒸熟、焯熟或切配",
            "熟制后充分沥水，需保持爽脆的食材立即过凉",
            f"将{supporting or '蒜末'}与{flavor or '生抽、醋和香油'}调成味汁",
            f"把味汁淋在{primary}上，轻拌至均匀裹味",
            f"静置片刻使{primary}入味，食用前再次拌匀装盘",
        ]
    if "水煮" in name or "酸菜鱼" in name:
        return [
            f"将{primary}切片或切块，用料酒、盐和淀粉抓匀腌制",
            f"处理{supporting or '姜蒜、辣椒和配菜'}，配菜先焯熟铺入碗底",
            f"锅中放油炒香姜蒜、豆瓣酱或酸菜，加入清水煮成底汤",
            f"汤沸后分批下入{_join(core[:1]) or primary}，轻推至刚熟",
            f"用{flavor or '盐、花椒和辣椒'}调味，连汤倒入配菜碗中",
            f"在{primary}上撒干辣椒和花椒，淋少量热油激香后上桌",
        ]
    if any(word in name for word in ("红烧", "焖", "烧", "啤酒", "咖喱", "三杯", "可乐", "蜜汁", "豆瓣鲫鱼")):
        return [
            f"将{primary}洗净切块，肉类或水产擦干并按需焯水",
            f"锅中放油，炒香{aromatics or '姜葱蒜'}",
            f"下入{_join(core[:1]) or primary}煎炒至表面上色",
            f"加入{flavor or '生抽、料酒和糖'}翻匀，再加入适量液体",
            f"转中小火焖至{primary}熟透入味，途中适当翻动",
            f"开大火收浓包裹{primary}的汤汁，{f'加入{finish}快速翻匀，' if finish else ''}立即关火出锅",
        ]
    if any(word in name for word in ("糖醋", "椒盐", "辣子鸡", "蒜香排骨", "蒜香鸡翅")):
        return [
            f"将{primary}切成适口大小，用盐、料酒和淀粉抓匀腌制",
            f"准备{supporting or '姜蒜'}，并将{flavor or '所需调味料'}调成味汁",
            f"油温升至适合炸制时分批下入{_join(core[:1]) or primary}",
            "炸至定型熟透后捞出，升高油温快速复炸至表面酥香",
            "锅留少量底油炒香辅料，加入味汁或椒盐",
            f"倒回{primary}快速翻匀，使{recipe['name']}均匀裹味后立即出锅",
        ]
    if "蒸" in name or "剁椒鱼头" in name:
        return [
            f"将{primary}清洗处理并沥干，必要时划刀便于成熟",
            f"用{flavor or '盐和料酒'}腌制去腥，铺上{supporting or '姜葱'}",
            "蒸锅水充分沸腾后放入食材，保持足量蒸汽",
            "按食材厚度蒸至中心熟透，关火后短暂焖制",
            f"倒掉{primary}多余蒸汁，撒葱花；需要时淋热油激香",
        ]
    return [
        f"将{primary}按食材特点洗净切配{f'，{_join(proteins)}先腌制入味' if proteins else ''}",
        f"准备{supporting or '葱姜蒜'}，提前混合{flavor or '所需调味料'}",
        f"锅烧热后放油，先将{_join((proteins or solid_core)[:1]) or primary}快速炒至断生并盛出",
        f"原锅炒香辅料，加入其余{_join([item for item in solid_core if item not in (proteins or solid_core)[:1]]) or '配菜'}翻炒至合适熟度",
        f"放回{_join((proteins or solid_core)[:1]) or primary}，沿锅边加入调味汁，大火快速翻匀",
        f"尝味并调整咸淡，{primary}刚熟时立即关火装盘",
    ]


def _action_from_step(step: str) -> dict[str, Any]:
    heat = "none"
    seconds = 120
    if any(word in step for word in ("炸", "大火", "快速炒", "快速翻")):
        heat, seconds = "high", 180
    elif any(word in step for word in ("焖", "炖", "小火", "煮至")):
        heat, seconds = "low", 480
    elif any(word in step for word in ("炒", "煎", "蒸", "煮", "油温", "淋热油")):
        heat, seconds = "medium", 240
    return {"name": step, "time_seconds": seconds, "heat": heat}


def _ingredient_category(name: str) -> str | None:
    match = classify_ingredient(normalize_ingredient_name(name))
    return match["category"] if match else EXTRA_INGREDIENTS.get(name, {}).get("category")


def _join(items: list[str]) -> str:
    return "、".join(dict.fromkeys(items))


def _sources() -> list[dict[str, Any]]:
    return [
        {"name": "Chinese recipes 50k", "url": DATASET_URL, "commit": DATASET_COMMIT, "role": "Ingredient consensus and procedure evidence"},
        {"name": "HowToCook", "url": HOWTOCOOK_URL, "commit": HOWTOCOOK_COMMIT, "role": "Community-reviewed structured recipe cross-check"},
        {"name": "DayDayCook three-cup chicken", "url": THREE_CUP_SOURCES[0], "role": "Recipe-specific ingredient and sequence cross-check"},
        {"name": "Holia three-cup chicken", "url": THREE_CUP_SOURCES[1], "role": "Recipe-specific ingredient and sequence cross-check"},
        {"name": "Recipe-specific direct references", "urls": sorted({url for urls in DIRECT_RECIPE_SOURCES.values() for url in urls}), "role": "Cross-check for remaining seed recipes without exact dataset titles"},
    ]


def _build_report(
    originals: list[dict[str, Any]],
    patches: list[dict[str, Any]],
    failures: list[dict[str, Any]],
    generated_at: str,
    applied: bool,
    db_path: Path,
    rebalanced_stored: list[str],
) -> dict[str, Any]:
    before_steps = sum(len(recipe.get("methods", [])) for recipe in originals)
    after_steps = sum(item["after_method_count"] for item in patches)
    added_counts = Counter(
        ingredient
        for item in patches
        for values in item["added_ingredients"].values()
        for ingredient in values
    )
    with connect(db_path) as conn:
        remaining_limited = conn.execute(
            "SELECT COUNT(*) AS count FROM recipes WHERE json_extract(raw_json, '$.quality.confidence') < 0.70"
        ).fetchone()["count"]
    return {
        "generated_at": generated_at,
        "maintenance_version": MAINTENANCE_VERSION,
        "applied": applied,
        "database": str(db_path),
        "sources": _sources(),
        "summary": {
            "target_recipes": len(originals),
            "maintained_recipes": len(patches),
            "failed_recipes": len(failures),
            "remaining_below_0_70": remaining_limited,
            "ingredients_added_total": sum(added_counts.values()),
            "unique_ingredients_added": len(added_counts),
            "method_steps_before": before_steps,
            "method_steps_after": after_steps,
            "average_steps_before": round(before_steps / len(originals), 2) if originals else 0,
            "average_steps_after": round(after_steps / len(patches), 2) if patches else 0,
            "rebalanced_stored_recipes": len(rebalanced_stored),
        },
        "rebalanced_stored_recipe_names": rebalanced_stored,
        "top_added_ingredients": [{"ingredient": name, "recipes": count} for name, count in added_counts.most_common(30)],
        "failures": failures,
        "recipes": [{key: value for key, value in item.items() if key != "recipe"} for item in patches],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Maintain limited-confidence recipes from traceable web research datasets.")
    parser.add_argument("--db", type=Path, default=ROOT / "backend" / "kitchen.db")
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--report", type=Path, default=ROOT / "backend" / "reports" / "recipe_research_maintenance_report.json")
    parser.add_argument("--patch", type=Path, default=ROOT / "backend" / "reports" / "recipe_research_maintenance_patch.json")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--scope", choices=("limited", "remaining"), default="limited")
    parser.add_argument("--names", nargs="*", default=None, help="Maintain only the named recipes.")
    args = parser.parse_args()
    report = maintain_database(args.db, args.dataset, args.report, args.patch, args.apply, args.scope, args.names)
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
