from __future__ import annotations

import json
from pathlib import Path
from typing import Any


INGREDIENT_ONTOLOGY: dict[str, dict[str, Any]] = {
    "番茄": {"category": "蔬菜", "aliases": ["西红柿", "蕃茄"], "substitutes": [], "flavor_profile": ["酸甜", "鲜"]},
    "鸡蛋": {"category": "蛋奶豆制品", "aliases": ["蛋"], "substitutes": ["鸭蛋"], "flavor_profile": ["鲜", "蛋香"]},
    "鸭蛋": {"category": "蛋奶豆制品", "aliases": [], "substitutes": ["鸡蛋"], "flavor_profile": ["鲜", "蛋香"]},
    "豆腐": {"category": "蛋奶豆制品", "aliases": ["嫩豆腐", "北豆腐", "老豆腐", "内酯豆腐"], "substitutes": ["豆皮"], "flavor_profile": ["豆香", "清淡"]},
    "豆皮": {"category": "蛋奶豆制品", "aliases": ["千张"], "substitutes": ["豆腐"], "flavor_profile": ["豆香"]},
    "猪肉": {"category": "肉类", "aliases": ["猪瘦肉", "猪里脊", "猪里脊肉", "五花肉"], "substitutes": ["猪排骨", "猪肉末"], "flavor_profile": ["肉香", "咸鲜"]},
    "猪排骨": {"category": "肉类", "aliases": ["排骨", "猪肋排"], "substitutes": ["猪肉"], "flavor_profile": ["骨香", "肉香"]},
    "猪肉末": {"category": "肉类", "aliases": ["肉末", "猪绞肉", "猪肉馅"], "substitutes": ["猪肉"], "flavor_profile": ["肉香", "咸鲜"]},
    "牛肉": {"category": "肉类", "aliases": ["牛肉末", "黄牛肉", "牛里脊"], "substitutes": ["牛肉片"], "flavor_profile": ["肉香", "鲜"]},
    "牛腩": {"category": "肉类", "aliases": [], "substitutes": ["牛肉"], "flavor_profile": ["胶质", "肉香"]},
    "牛肉片": {"category": "肉类", "aliases": ["牛肉卷"], "substitutes": ["牛肉"], "flavor_profile": ["肉香"]},
    "鸡肉": {"category": "肉类", "aliases": ["整鸡"], "substitutes": ["鸡腿", "鸡胸"], "flavor_profile": ["鲜", "肉香"]},
    "鸡腿肉": {"category": "肉类", "aliases": ["鸡腿"], "substitutes": ["鸡肉"], "flavor_profile": ["鲜嫩"]},
    "鸡翅": {"category": "肉类", "aliases": [], "substitutes": ["鸡腿"], "flavor_profile": ["胶质", "肉香"]},
    "鸡胸肉": {"category": "肉类", "aliases": ["鸡胸"], "substitutes": ["鸡肉"], "flavor_profile": ["清淡"]},
    "羊肉": {"category": "肉类", "aliases": [], "substitutes": [], "flavor_profile": ["膻香", "肉香"]},
    "黄鱼": {"category": "水产", "aliases": ["黄花鱼"], "substitutes": ["鲈鱼", "带鱼"], "flavor_profile": ["鲜", "海味"]},
    "带鱼": {"category": "水产", "aliases": [], "substitutes": ["黄鱼"], "flavor_profile": ["海味", "鲜"]},
    "鲈鱼": {"category": "水产", "aliases": [], "substitutes": ["黄鱼"], "flavor_profile": ["鲜", "清甜"]},
    "虾": {"category": "水产", "aliases": ["鲜虾", "虾仁", "大虾"], "substitutes": [], "flavor_profile": ["鲜甜", "海味"]},
    "螃蟹": {"category": "水产", "aliases": ["蟹"], "substitutes": [], "flavor_profile": ["鲜甜", "蟹香"]},
    "贝类": {"category": "水产", "aliases": ["蛤蜊", "花蛤"], "substitutes": [], "flavor_profile": ["鲜甜", "海味"]},
    "海螺": {"category": "水产", "aliases": [], "substitutes": ["贝类"], "flavor_profile": ["鲜", "韧"]},
    "青椒": {"category": "蔬菜", "aliases": ["小青椒"], "substitutes": ["小米椒"], "flavor_profile": ["清香", "微辣"]},
    "茄子": {"category": "蔬菜", "aliases": [], "substitutes": [], "flavor_profile": ["绵软"]},
    "土豆": {"category": "蔬菜", "aliases": ["马铃薯"], "substitutes": [], "flavor_profile": ["粉糯"]},
    "白菜": {"category": "蔬菜", "aliases": [], "substitutes": ["菠菜"], "flavor_profile": ["清甜"]},
    "菠菜": {"category": "蔬菜", "aliases": [], "substitutes": ["白菜"], "flavor_profile": ["清香"]},
    "西兰花": {"category": "蔬菜", "aliases": [], "substitutes": ["菠菜", "白菜"], "flavor_profile": ["清香"]},
    "洋葱": {"category": "芳香基础", "aliases": [], "substitutes": ["葱"], "flavor_profile": ["甜香", "辛香"]},
    "葱": {"category": "芳香基础", "aliases": ["大葱", "葱花"], "substitutes": ["小葱", "洋葱"], "flavor_profile": ["葱香", "辛香"]},
    "小葱": {"category": "芳香基础", "aliases": ["香葱"], "substitutes": ["葱", "香菜"], "flavor_profile": ["葱香", "清香"]},
    "姜": {"category": "芳香基础", "aliases": ["生姜"], "substitutes": [], "flavor_profile": ["辛香", "去腥"]},
    "蒜": {"category": "芳香基础", "aliases": ["大蒜"], "substitutes": ["蒜苗"], "flavor_profile": ["蒜香", "辛香"]},
    "香菜": {"category": "芳香基础", "aliases": ["芫荽"], "substitutes": ["小葱"], "flavor_profile": ["清香"]},
    "九层塔": {"category": "芳香基础", "aliases": ["金不换", "罗勒"], "substitutes": ["香菜"], "flavor_profile": ["草本香", "辛香"]},
    "八角": {"category": "香料", "aliases": ["大料"], "substitutes": ["五香粉"], "flavor_profile": ["甜香", "卤香"]},
    "桂皮": {"category": "香料", "aliases": ["肉桂"], "substitutes": ["五香粉"], "flavor_profile": ["甜香"]},
    "香叶": {"category": "香料", "aliases": ["月桂叶"], "substitutes": [], "flavor_profile": ["草本香"]},
    "花椒": {"category": "香料", "aliases": ["花椒粉"], "substitutes": [], "flavor_profile": ["麻香"]},
    "干辣椒": {"category": "香料", "aliases": [], "substitutes": ["辣椒", "辣椒油"], "flavor_profile": ["辣", "焦香"]},
    "辣椒": {"category": "蔬菜", "aliases": ["小米椒"], "substitutes": ["干辣椒", "辣椒油"], "flavor_profile": ["辣", "清香"]},
    "黑胡椒": {"category": "香料", "aliases": ["黑胡椒粉"], "substitutes": ["黑胡椒酱"], "flavor_profile": ["辛辣", "西式香"]},
    "盐": {"category": "基础调味", "aliases": [], "substitutes": [], "flavor_profile": ["咸"]},
    "糖": {"category": "基础调味", "aliases": ["白糖", "冰糖", "红糖"], "substitutes": ["白糖", "冰糖", "红糖"], "flavor_profile": ["甜"]},
    "生抽": {"category": "液体调味", "aliases": [], "substitutes": ["酱油"], "flavor_profile": ["咸鲜", "酱香"]},
    "老抽": {"category": "液体调味", "aliases": [], "substitutes": ["生抽"], "flavor_profile": ["酱香", "上色"]},
    "料酒": {"category": "液体调味", "aliases": ["黄酒"], "substitutes": ["黄酒"], "flavor_profile": ["酒香", "去腥"]},
    "米酒": {"category": "液体调味", "aliases": ["台湾米酒"], "substitutes": ["黄酒"], "flavor_profile": ["米香", "酒香"]},
    "高汤": {"category": "液体调味", "aliases": ["上汤"], "substitutes": ["清水"], "flavor_profile": ["鲜", "醇厚"]},
    "米醋": {"category": "液体调味", "aliases": [], "substitutes": ["香醋", "白醋"], "flavor_profile": ["酸", "清香"]},
    "香醋": {"category": "液体调味", "aliases": ["镇江香醋"], "substitutes": ["米醋"], "flavor_profile": ["酸", "醇香"]},
    "白醋": {"category": "液体调味", "aliases": [], "substitutes": ["米醋"], "flavor_profile": ["酸", "清爽"]},
    "蚝油": {"category": "液体调味", "aliases": [], "substitutes": ["生抽"], "flavor_profile": ["咸鲜", "鲜甜"]},
    "豆瓣酱": {"category": "复合调味", "aliases": ["郫县豆瓣", "郫县豆瓣酱"], "substitutes": ["辣椒酱", "豆豉"], "flavor_profile": ["酱香", "辣", "咸鲜"]},
    "番茄酱": {"category": "复合调味", "aliases": ["蕃茄酱"], "substitutes": ["番茄"], "flavor_profile": ["酸甜", "浓郁"]},
    "泡椒": {"category": "复合调味", "aliases": ["泡辣椒"], "substitutes": ["辣椒"], "flavor_profile": ["酸辣", "发酵香"]},
    "豆豉": {"category": "复合调味", "aliases": [], "substitutes": ["豆瓣酱"], "flavor_profile": ["豉香", "咸鲜"]},
    "淀粉": {"category": "基础调味", "aliases": ["玉米淀粉", "土豆淀粉", "水淀粉"], "substitutes": ["玉米淀粉", "土豆淀粉"], "flavor_profile": ["勾芡", "顺滑"]},
    "芝麻油": {"category": "油脂", "aliases": ["香油"], "substitutes": [], "flavor_profile": ["坚果香"]},
    "红油": {"category": "油脂", "aliases": ["辣椒油"], "substitutes": ["芝麻油"], "flavor_profile": ["辣", "油香"]},
    "食用油": {"category": "油脂", "aliases": [], "substitutes": ["花生油", "菜籽油", "玉米油"], "flavor_profile": ["油润"]},
    "花生油": {"category": "油脂", "aliases": [], "substitutes": ["食用油"], "flavor_profile": ["坚果香"]},
    "菜籽油": {"category": "油脂", "aliases": [], "substitutes": ["食用油"], "flavor_profile": ["油香"]},
    "玉米油": {"category": "油脂", "aliases": [], "substitutes": ["食用油"], "flavor_profile": ["清淡"]},
    "橄榄油": {"category": "油脂", "aliases": [], "substitutes": ["食用油"], "flavor_profile": ["果香"]},
    "黄油": {"category": "油脂", "aliases": ["butter"], "substitutes": ["橄榄油"], "flavor_profile": ["奶香"]},
    "香菇": {"category": "菌菇", "aliases": [], "substitutes": ["蘑菇"], "flavor_profile": ["菌香", "鲜"]},
    "木耳": {"category": "菌菇", "aliases": [], "substitutes": [], "flavor_profile": ["爽脆", "清淡"]},
    "蘑菇": {"category": "菌菇", "aliases": [], "substitutes": ["香菇"], "flavor_profile": ["菌香", "鲜"]},
    "米饭": {"category": "主食", "aliases": [], "substitutes": ["面条"], "flavor_profile": ["米香"]},
    "粉丝": {"category": "主食", "aliases": [], "substitutes": [], "flavor_profile": ["爽滑"]},
    "河粉": {"category": "主食", "aliases": ["粿条"], "substitutes": ["米粉"], "flavor_profile": ["米香", "爽滑"]},
    "米粉": {"category": "主食", "aliases": ["米线"], "substitutes": ["河粉"], "flavor_profile": ["米香", "爽滑"]},
    "面粉": {"category": "主食", "aliases": ["低筋面粉"], "substitutes": [], "flavor_profile": ["麦香"]},
    "面条": {"category": "主食", "aliases": ["挂面", "鲜面"], "substitutes": ["米粉", "河粉"], "flavor_profile": ["麦香", "爽滑"]},
    "意面": {"category": "主食", "aliases": ["意大利面"], "substitutes": ["面条"], "flavor_profile": ["麦香", "筋道"]},
    "冬瓜": {"category": "蔬菜", "aliases": [], "substitutes": ["萝卜"], "flavor_profile": ["清甜"]},
    "萝卜": {"category": "蔬菜", "aliases": ["白萝卜"], "substitutes": ["冬瓜"], "flavor_profile": ["清甜"]},
    "胡萝卜": {"category": "蔬菜", "aliases": [], "substitutes": [], "flavor_profile": ["清甜"]},
    "黄瓜": {"category": "蔬菜", "aliases": [], "substitutes": [], "flavor_profile": ["清脆", "清香"]},
    "韭菜": {"category": "蔬菜", "aliases": [], "substitutes": ["青蒜"], "flavor_profile": ["辛香"]},
    "丝瓜": {"category": "蔬菜", "aliases": [], "substitutes": ["冬瓜"], "flavor_profile": ["清甜"]},
    "四季豆": {"category": "蔬菜", "aliases": ["豆角"], "substitutes": [], "flavor_profile": ["清香"]},
    "青菜": {"category": "蔬菜", "aliases": [], "substitutes": ["白菜", "菠菜"], "flavor_profile": ["清甜"]},
    "生菜": {"category": "蔬菜", "aliases": [], "substitutes": ["油麦菜"], "flavor_profile": ["清脆"]},
    "油麦菜": {"category": "蔬菜", "aliases": [], "substitutes": ["生菜"], "flavor_profile": ["清香"]},
    "蒜苔": {"category": "蔬菜", "aliases": [], "substitutes": ["青蒜"], "flavor_profile": ["蒜香", "清脆"]},
    "芹菜": {"category": "蔬菜", "aliases": [], "substitutes": [], "flavor_profile": ["清香"]},
    "苦瓜": {"category": "蔬菜", "aliases": [], "substitutes": [], "flavor_profile": ["苦", "清爽"]},
    "青蒜": {"category": "芳香基础", "aliases": [], "substitutes": ["蒜苗"], "flavor_profile": ["蒜香", "辛香"]},
    "莲藕": {"category": "蔬菜", "aliases": [], "substitutes": [], "flavor_profile": ["脆甜"]},
    "山药": {"category": "蔬菜", "aliases": [], "substitutes": [], "flavor_profile": ["粉糯", "清淡"]},
    "豆芽": {"category": "蔬菜", "aliases": [], "substitutes": [], "flavor_profile": ["清脆"]},
    "杂蔬": {"category": "蔬菜", "aliases": [], "substitutes": [], "flavor_profile": ["清甜"]},
    "板栗": {"category": "坚果种子", "aliases": [], "substitutes": [], "flavor_profile": ["甜糯"]},
    "花生米": {"category": "坚果种子", "aliases": [], "substitutes": ["腰果"], "flavor_profile": ["坚果香"]},
    "腰果": {"category": "坚果种子", "aliases": [], "substitutes": ["花生米"], "flavor_profile": ["坚果香"]},
    "玉米": {"category": "蔬菜", "aliases": ["玉米粒"], "substitutes": [], "flavor_profile": ["甜", "清香"]},
    "菠萝": {"category": "水果", "aliases": [], "substitutes": [], "flavor_profile": ["酸甜"]},
    "鸭肉": {"category": "肉类", "aliases": [], "substitutes": ["鸡肉"], "flavor_profile": ["肉香", "鲜"]},
    "鱼": {"category": "水产", "aliases": ["鱼片", "草鱼片"], "substitutes": ["鲈鱼", "黄鱼"], "flavor_profile": ["鲜", "水产"]},
    "鲫鱼": {"category": "水产", "aliases": [], "substitutes": ["鲈鱼"], "flavor_profile": ["鲜", "清甜"]},
    "鱼头": {"category": "水产", "aliases": [], "substitutes": ["鱼"], "flavor_profile": ["鲜", "胶质"]},
    "鲳鱼": {"category": "水产", "aliases": [], "substitutes": ["黄鱼"], "flavor_profile": ["鲜", "海味"]},
    "扇贝": {"category": "水产", "aliases": [], "substitutes": ["贝类"], "flavor_profile": ["鲜甜", "海味"]},
    "鱿鱼": {"category": "水产", "aliases": [], "substitutes": ["虾"], "flavor_profile": ["鲜", "韧"]},
    "海带": {"category": "水产", "aliases": [], "substitutes": ["紫菜"], "flavor_profile": ["海味", "鲜"]},
    "紫菜": {"category": "水产", "aliases": [], "substitutes": ["海带"], "flavor_profile": ["海味", "鲜"]},
    "虾皮": {"category": "水产", "aliases": [], "substitutes": ["虾"], "flavor_profile": ["鲜", "海味"]},
    "咖喱块": {"category": "复合调味", "aliases": [], "substitutes": [], "flavor_profile": ["咖喱香", "辛香"]},
    "孜然粉": {"category": "香料", "aliases": [], "substitutes": [], "flavor_profile": ["孜然香"]},
    "白胡椒": {"category": "香料", "aliases": ["白胡椒粉"], "substitutes": ["黑胡椒"], "flavor_profile": ["辛香"]},
    "甜面酱": {"category": "复合调味", "aliases": [], "substitutes": ["豆瓣酱"], "flavor_profile": ["酱香", "甜"]},
    "黑胡椒酱": {"category": "复合调味", "aliases": [], "substitutes": ["黑胡椒"], "flavor_profile": ["辛香", "咸鲜"]},
    "腐乳": {"category": "复合调味", "aliases": [], "substitutes": [], "flavor_profile": ["发酵香", "咸鲜"]},
    "榨菜": {"category": "腌制菜", "aliases": [], "substitutes": ["梅干菜"], "flavor_profile": ["咸鲜", "脆"]},
    "梅干菜": {"category": "腌制菜", "aliases": [], "substitutes": ["榨菜"], "flavor_profile": ["咸鲜", "干香"]},
    "酸萝卜": {"category": "腌制菜", "aliases": [], "substitutes": ["酸菜"], "flavor_profile": ["酸", "爽脆"]},
    "酸菜": {"category": "腌制菜", "aliases": [], "substitutes": ["酸萝卜"], "flavor_profile": ["酸", "咸鲜"]},
    "剁椒": {"category": "复合调味", "aliases": [], "substitutes": ["干辣椒"], "flavor_profile": ["辣", "咸鲜"]},
    "椒盐": {"category": "复合调味", "aliases": [], "substitutes": ["盐", "花椒"], "flavor_profile": ["咸", "椒香"]},
    "可乐": {"category": "液体调味", "aliases": [], "substitutes": ["糖"], "flavor_profile": ["甜", "焦糖"]},
    "蜂蜜": {"category": "基础调味", "aliases": [], "substitutes": ["糖"], "flavor_profile": ["甜", "花香"]},
    "鸡精": {"category": "基础调味", "aliases": [], "substitutes": ["盐"], "flavor_profile": ["鲜", "咸"]},
    "味精": {"category": "基础调味", "aliases": [], "substitutes": ["鸡精"], "flavor_profile": ["鲜"]},
    "白芝麻": {"category": "坚果种子", "aliases": ["芝麻"], "substitutes": [], "flavor_profile": ["坚果香"]},
    "啤酒": {"category": "液体调味", "aliases": [], "substitutes": ["料酒"], "flavor_profile": ["麦芽香", "酒香"]},
    "薏米": {"category": "谷物", "aliases": [], "substitutes": [], "flavor_profile": ["谷香", "清淡"]},
    "鸡蛋清": {"category": "蛋奶豆制品", "aliases": [], "substitutes": ["鸡蛋"], "flavor_profile": ["蛋香", "清淡"]},
    "咸蛋": {"category": "蛋奶豆制品", "aliases": ["咸鸭蛋"], "substitutes": ["皮蛋"], "flavor_profile": ["咸鲜", "蛋香"]},
    "豆腐皮": {"category": "蛋奶豆制品", "aliases": ["千张"], "substitutes": ["豆皮"], "flavor_profile": ["豆香"]},
    "腐竹": {"category": "蛋奶豆制品", "aliases": [], "substitutes": ["豆皮"], "flavor_profile": ["豆香"]},
    "皮蛋": {"category": "蛋奶豆制品", "aliases": [], "substitutes": ["鸭蛋"], "flavor_profile": ["鲜", "碱香"]},
    "火腿": {"category": "肉类", "aliases": [], "substitutes": ["腊肠"], "flavor_profile": ["咸鲜", "肉香"]},
    "腊肠": {"category": "肉类", "aliases": [], "substitutes": ["火腿"], "flavor_profile": ["甜咸", "肉香"]},
    "香椿": {"category": "蔬菜", "aliases": [], "substitutes": [], "flavor_profile": ["清香", "特殊香"]},
}


BUILTIN_INGREDIENT_ONTOLOGY_KEYS = frozenset(INGREDIENT_ONTOLOGY)
WORLD_ONTOLOGY_PATCH = Path(__file__).resolve().parents[2] / "data" / "world_ingredient_ontology_patch.json"
if WORLD_ONTOLOGY_PATCH.exists():
    world_patch = json.loads(WORLD_ONTOLOGY_PATCH.read_text(encoding="utf-8"))
    for canonical, info in world_patch.get("ingredients", {}).items():
        INGREDIENT_ONTOLOGY.setdefault(canonical, info)

CATEGORY_CORRECTIONS_PATH = Path(__file__).resolve().parents[2] / "data" / "ingredient_category_corrections.json"
INGREDIENT_CATEGORY_CORRECTIONS: dict[str, str] = {}
if CATEGORY_CORRECTIONS_PATH.exists():
    correction_document = json.loads(CATEGORY_CORRECTIONS_PATH.read_text(encoding="utf-8"))
    INGREDIENT_CATEGORY_CORRECTIONS = correction_document.get("corrections", {})
    for ingredient, category in INGREDIENT_CATEGORY_CORRECTIONS.items():
        info = INGREDIENT_ONTOLOGY.setdefault(
            ingredient,
            {"category": category, "aliases": [], "substitutes": [], "flavor_profile": []},
        )
        info["category"] = category


def _alias_index() -> dict[str, str]:
    aliases: dict[str, str] = {}
    for canonical, info in INGREDIENT_ONTOLOGY.items():
        aliases[canonical] = canonical
        for alias in info.get("aliases", []):
            aliases[alias] = canonical
    return aliases


def classify_ingredient(name: str) -> dict[str, Any] | None:
    canonical = _alias_index().get(name)
    if not canonical:
        return None
    info = dict(INGREDIENT_ONTOLOGY[canonical])
    info["canonical"] = canonical
    return info


def ontology_items() -> list[dict[str, Any]]:
    return [{"name": name, **data} for name, data in INGREDIENT_ONTOLOGY.items()]
