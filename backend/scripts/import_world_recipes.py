from __future__ import annotations

import argparse
import ast
from collections import Counter, defaultdict
from datetime import datetime, timezone
from difflib import SequenceMatcher
import json
import math
from pathlib import Path
import re
import shutil
import sqlite3
import sys
import unicodedata
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.app.repository import connect, import_recipe, merge_ingredient_ontology
from backend.app.services.normalization import normalize_ingredient_name
from backend.app.services.ontology import (
    BUILTIN_INGREDIENT_ONTOLOGY_KEYS,
    INGREDIENT_CATEGORY_CORRECTIONS,
    INGREDIENT_ONTOLOGY,
    classify_ingredient,
)
from backend.app.services.validation import validate_recipe


PUBLIC_DOMAIN_REPO = "https://github.com/ronaldl29/public-domain-recipes"
PUBLIC_DOMAIN_SITE = "https://publicdomainrecipes.com"
PUBLIC_DOMAIN_LICENSE = "https://github.com/ronaldl29/public-domain-recipes/blob/main/LICENSE.md"
THEMEALDB_API_GUIDE = "https://www.themealdb.com/docs_api_guide.php"
VERSION = "2026-08-19.world-recipes.v3"
ZH_TRANSLATION_PATH = ROOT / "backend" / "data" / "world_recipe_zh_translation.json"
KNOWN_OBSOLETE_GENERATED_INGREDIENTS = {
    "Rab Meat", "Pcs Salmon Fillet", "Beef Meat", "Block Of Feta",
    "Egg Yolk Whisked To Brush Cookies", "Bone-In", "Taco-Meat",
    "Or Pickled Beets", "Potatoes Per", "Normal Sized Cucumbers Per", "Kefir About Per",
    "印度综合鸡肉调味料",
}


def load_zh_translation(path: Path = ZH_TRANSLATION_PATH) -> dict[str, Any]:
    if not path.exists():
        return {"ingredients": {}, "methods": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {
        "ingredients": data.get("ingredients", {}),
        "methods": data.get("methods", {}),
    }


WORLD_ZH_TRANSLATION = load_zh_translation()


def translate_visible_ingredient(name: str, translations: dict[str, Any] | None = None) -> str:
    data = translations if translations is not None else WORLD_ZH_TRANSLATION
    entry = data.get("ingredients", {}).get(name)
    return str(entry.get("zh", name)) if isinstance(entry, dict) else name


def translate_visible_method(step: str, translations: dict[str, Any] | None = None) -> str:
    data = translations if translations is not None else WORLD_ZH_TRANSLATION
    return str(data.get("methods", {}).get(step, step))

CUISINE_TAGS = {
    "american": "美国菜", "argentinian": "阿根廷菜", "australian": "澳大利亚菜",
    "austrian": "奥地利菜", "belgian": "比利时菜", "brazilian": "巴西菜",
    "cajun": "卡真菜", "danish": "丹麦菜", "dominican": "多米尼加菜",
    "dutch": "荷兰菜", "english": "英国菜", "filipino": "菲律宾菜",
    "finnish": "芬兰菜", "french": "法国菜", "galician": "加利西亚菜",
    "german": "德国菜", "greek": "希腊菜", "hungarian": "匈牙利菜",
    "indian": "印度菜", "indonesian": "印度尼西亚菜", "irish": "爱尔兰菜",
    "israeli": "以色列菜", "italian": "意大利菜", "japanese": "日本菜",
    "lebanese": "黎巴嫩菜", "lithuanian": "立陶宛菜", "mediterranean": "地中海菜",
    "mexican": "墨西哥菜", "middle eastern": "中东菜", "new zealand": "新西兰菜",
    "palestinian": "巴勒斯坦菜", "peruvian": "秘鲁菜", "polish": "波兰菜",
    "portuguese": "葡萄牙菜", "quebec": "魁北克菜", "romanian": "罗马尼亚菜",
    "russian": "俄罗斯菜", "spanish": "西班牙菜", "swedish": "瑞典菜",
    "swiss": "瑞士菜", "thai": "泰国菜", "tunisian": "突尼斯菜",
    "turkish": "土耳其菜", "ukrainian": "乌克兰菜", "uzbek": "乌兹别克菜",
    "venezuelan": "委内瑞拉菜", "vietnamese": "越南菜", "yucatecan": "尤卡坦菜",
}

CATEGORY_TAGS = {
    "soup": "汤羹", "stew": "炖菜", "salad": "沙拉", "bread": "烘焙",
    "baking": "烘焙", "dessert": "甜点", "sweet": "甜点", "pasta": "意面",
    "rice": "主食", "breakfast": "早餐", "side": "配菜", "snack": "小吃",
    "curry": "咖喱", "seafood": "海鲜", "fish": "海鲜", "chicken": "禽类",
    "beef": "肉类", "pork": "肉类", "lamb": "肉类", "vegetables": "素菜",
    "fasting": "素菜", "pizza": "披萨", "pancake": "煎饼", "cookies": "饼干",
}

TRANSLATIONS = {
    "tomato": "番茄", "tomatoes": "番茄", "plum tomatoes": "番茄", "tomato paste": "番茄酱",
    "tomato puree": "番茄酱", "egg": "鸡蛋", "eggs": "鸡蛋", "egg yolks": "蛋黄",
    "egg whites": "鸡蛋清", "chicken": "鸡肉", "chicken breast": "鸡胸肉",
    "chicken breasts": "鸡胸肉", "chicken thighs": "鸡腿肉", "beef": "牛肉",
    "ground beef": "牛肉末", "pork": "猪肉", "ground pork": "猪肉末", "pork belly": "五花肉",
    "lamb": "羊肉", "lamb mince": "羊肉末", "fish": "鱼", "salmon": "三文鱼",
    "cod": "鳕鱼", "tuna": "金枪鱼", "shrimp": "虾", "prawns": "虾", "crab": "螃蟹",
    "onion": "洋葱", "onions": "洋葱", "red onion": "红洋葱", "garlic": "蒜",
    "ginger": "姜", "scallions": "小葱", "spring onions": "小葱", "cilantro": "香菜",
    "coriander": "香菜", "basil": "罗勒", "parsley": "欧芹", "thyme": "百里香",
    "rosemary": "迷迭香", "bay leaf": "香叶", "bay leaves": "香叶", "potato": "土豆",
    "potatoes": "土豆", "sweet potato": "红薯", "carrot": "胡萝卜", "carrots": "胡萝卜",
    "eggplant": "茄子", "aubergine": "茄子", "zucchini": "西葫芦", "broccoli": "西兰花",
    "spinach": "菠菜", "cabbage": "卷心菜", "mushrooms": "蘑菇", "mushroom": "蘑菇",
    "bell peppers": "甜椒", "bell pepper": "甜椒", "red pepper": "红椒", "green pepper": "青椒",
    "jalapeno": "墨西哥辣椒", "chilli": "辣椒", "chili": "辣椒", "corn": "玉米",
    "peas": "豌豆", "green beans": "四季豆", "beans": "豆类", "chickpeas": "鹰嘴豆",
    "lentils": "小扁豆", "rice": "米饭", "basmati rice": "印度香米", "pasta": "意面",
    "spaghetti": "意面", "flour": "面粉", "plain flour": "面粉", "all purpose flour": "面粉",
    "cornstarch": "淀粉", "bread": "面包", "breadcrumbs": "面包糠", "oats": "燕麦",
    "milk": "牛奶", "cream": "奶油", "heavy cream": "奶油", "yogurt": "酸奶",
    "plain yogurt": "酸奶", "butter": "黄油", "cheese": "奶酪", "parmesan": "帕玛森奶酪",
    "mozzarella": "马苏里拉奶酪", "olive oil": "橄榄油", "vegetable oil": "食用油",
    "oil": "食用油", "salt": "盐", "pepper": "黑胡椒", "black pepper": "黑胡椒",
    "sugar": "糖", "brown sugar": "红糖", "honey": "蜂蜜", "soy sauce": "生抽",
    "vinegar": "白醋", "rice vinegar": "米醋", "red wine vinegar": "红酒醋",
    "lemon": "柠檬", "lemon juice": "柠檬汁", "lime": "青柠", "lime juice": "青柠汁",
    "paprika": "红甜椒粉", "cumin": "孜然粉", "ground cumin": "孜然粉",
    "cinnamon": "桂皮", "ground cinnamon": "桂皮", "chilli powder": "辣椒粉",
    "chili powder": "辣椒粉", "cayenne pepper": "辣椒粉", "water": "清水", "stock": "高汤",
    "chicken stock": "鸡汤", "beef stock": "牛肉高汤", "white wine": "白葡萄酒",
    "red wine": "红葡萄酒", "mustard": "芥末", "mayonnaise": "蛋黄酱", "coconut milk": "椰奶",
    "peanut butter": "花生酱", "almonds": "杏仁", "peanuts": "花生米", "walnuts": "核桃",
    "bacon": "培根", "sardines": "沙丁鱼", "sausages": "香肠", "ham": "火腿",
    "veal cutlets": "小牛肉排", "clams": "蛤蜊", "chopped clams": "蛤蜊",
    "chicken broth": "鸡汤", "beef broth": "牛肉高汤", "half and half": "淡奶油",
    "unsalted butter": "黄油", "caster sugar": "糖", "cornflour": "淀粉",
    "bread crumbs": "面包糠", "panko breadcrumbs": "面包糠", "sour cream": "酸奶油",
    "whipped cream": "奶油", "cheddar cheese": "切达奶酪", "feta": "菲达奶酪",
    "fusilli pasta": "螺旋意面", "noodles": "面条", "grits": "玉米糊",
    "chicken broth": "鸡汤", "clam juice": "蛤蜊汁", "white vinegar": "白醋",
    "dijon mustard": "第戎芥末", "worcestershire sauce": "伍斯特酱",
    "baking powder": "泡打粉", "baking soda": "小苏打", "vanilla extract": "香草精",
    "nutmeg": "肉豆蔻", "marjoram": "马郁兰", "old bay seasoning": "Old Bay 调味料",
    "jumbo shrimp": "虾", "grits": "玉米糊", "porkchops": "猪排", "pork chop": "猪排",
    "whole chicken": "整鸡", "whole ckicken": "整鸡", "onions of any kind": "洋葱",
    "chives": "细香葱", "celery": "芹菜", "leek": "韭葱", "pears": "梨", "apples": "苹果",
    "cantaloupe": "哈密瓜", "allspice": "多香果", "cayenne": "辣椒粉", "white pepper": "白胡椒",
    "kosher salt": "盐", "tomato sauce": "番茄酱", "whole milk": "牛奶",
    "evaporated milk": "淡奶", "green olives": "青橄榄", "bouillon cube": "高汤块",
    "chicken bouillon cube": "鸡汤块", "sausages": "香肠", "sausage": "香肠",
    "vanilla bean": "香草荚", "water": "清水", "boiling water": "清水",
    "all-purpose flour": "面粉", "instant dry yeast": "干酵母", "active dry yeast": "干酵母",
    "lard": "猪油", "sriracha": "是拉差辣椒酱", "chilli flakes": "辣椒碎",
    "dried basil": "罗勒", "green onions": "小葱", "italian parsley": "欧芹",
    "ckicken": "整鸡", "pears": "梨", "white bread": "面包", "fusilli noodles": "螺旋意面",
    "majaron": "马郁兰", "majoran": "马郁兰", "vanilla essence": "香草精",
    "enriched long grain rice": "长粒米", "pama porridge rice": "粥米", "bouillon cube vegetable": "蔬菜高汤块",
    "sausage rookworst": "荷兰熏肠", "salt and pepper": "盐和黑胡椒", "clam juice or dashi stock": "高汤",
    "garam masala chicken masala": "印度综合香料",
    "pcs salmon fillet": "三文鱼", "salmon fillet": "三文鱼", "salmon fillets": "三文鱼",
    "beef meat": "牛肉", "block of feta": "菲达奶酪", "egg yolk whisked to brush cookies": "蛋黄",
    "fresh or pickled beets": "甜菜根", "or pickled beets": "甜菜根", "potatoes per": "土豆",
    "normal sized cucumbers per": "黄瓜", "kefir about per": "开菲尔", "taco-meat": "牛肉末",
    "chicken thigh": "鸡腿肉", "chicken thighs": "鸡腿肉", "crab meat": "蟹肉",
}

TRANSLATION_CATEGORIES = {
    "肉类": {"鸡肉", "鸡胸肉", "鸡腿肉", "整鸡", "牛肉", "牛肉末", "猪肉", "猪肉末", "五花肉", "培根", "香肠", "火腿", "羊肉", "羊肉末", "小牛肉排", "猪排"},
    "水产": {"鱼", "三文鱼", "鳕鱼", "金枪鱼", "虾", "螃蟹", "沙丁鱼", "蛤蜊"},
    "主食": {"米饭", "印度香米", "意面", "螺旋意面", "面条", "面粉", "面包", "面包糠", "燕麦", "玉米糊"},
    "蛋奶豆制品": {"鸡蛋", "蛋黄", "鸡蛋清", "牛奶", "淡奶", "奶油", "淡奶油", "酸奶", "酸奶油", "奶酪", "切达奶酪", "帕玛森奶酪", "马苏里拉奶酪", "菲达奶酪"},
    "油脂": {"橄榄油", "食用油", "黄油", "猪油"},
    "水果": {"柠檬", "青柠", "苹果", "梨", "哈密瓜", "红薯"},
    "芳香基础": {"洋葱", "红洋葱", "蒜", "姜", "小葱", "细香葱", "香菜", "罗勒", "欧芹", "百里香", "迷迭香", "马郁兰", "韭葱"},
    "调味": {"清水", "番茄酱", "盐", "盐和黑胡椒", "黑胡椒", "白胡椒", "糖", "红糖", "蜂蜜", "生抽", "白醋", "米醋", "红酒醋", "柠檬汁", "青柠汁", "红甜椒粉", "孜然粉", "桂皮", "辣椒粉", "辣椒碎", "高汤", "鸡汤", "牛肉高汤", "高汤块", "鸡汤块", "蔬菜高汤块", "白葡萄酒", "红葡萄酒", "芥末", "第戎芥末", "蛋黄酱", "花生酱", "伍斯特酱", "Old Bay 调味料", "泡打粉", "小苏打", "香草精", "香草荚", "肉豆蔻", "多香果", "是拉差辣椒酱", "蛤蜊汁", "淀粉"},
}

SEASONING_TOKENS = {
    "salt", "pepper", "sugar", "vinegar", "sauce", "paste", "powder", "spice", "cumin",
    "paprika", "cinnamon", "mustard", "honey", "stock", "wine", "juice", "extract", "syrup",
}
OIL_TOKENS = {"oil", "butter", "lard", "ghee", "margarine"}
MEASURE_WORDS = {
    "cup", "cups", "tablespoon", "tablespoons", "tbsp", "teaspoon", "teaspoons", "tsp",
    "pound", "pounds", "lb", "lbs", "ounce", "ounces", "oz", "gram", "grams", "g", "kg",
    "ml", "liter", "liters", "litre", "litres", "clove", "cloves", "slice", "slices",
    "piece", "pieces", "sprig", "sprigs", "pinch", "pinches", "handful", "handfuls", "kilo",
    "can", "cans", "tin", "tins", "jar", "jars", "packet", "packets", "bunch", "bunches",
    "glass", "glasses", "stick", "sticks", "bowl", "bowls", "box", "boxes",
    "dl", "qt", "qts", "pt", "pts", "gm", "gms", "tb", "tbs", "thumb", "splash",
    "pot", "pots", "sheet", "sheets", "package", "packages", "envelope", "serving", "servings", "pc", "pcs",
}
LEADING_QUANTITY_WORDS = {
    "a", "an", "the", "one", "two", "three", "four", "five", "six", "half", "quarter",
    "few", "several", "some", "small", "medium", "large", "jumbo", "full", "ample", "amount", "hint", "sized",
}
PREPARATION_WORDS = {
    "chopped", "diced", "sliced", "minced", "crushed", "grated", "shredded", "melted",
    "cooked", "fresh", "freshly", "ground", "finely", "roughly", "peeled", "seeded",
    "washed", "smoked", "boiled", "warm", "cold", "hot", "optional", "cut", "rinsed",
    "drained", "split", "beaten", "quartered", "halved", "pitted", "packed", "tied", "divided",
    "mixed", "uncooked", "un-cooked", "whole", "boneless", "skinless",
}
EQUIPMENT_PHRASES = {"glass marbles", "marbles", "sieve", "cheese cloth", "glass jar", "wood chips", "kettle"}


def parse_repository(repo: Path) -> list[dict[str, Any]]:
    records = []
    for path in sorted((repo / "content").glob("*.md")):
        text = path.read_text(encoding="utf-8", errors="ignore")
        front = _frontmatter(text)
        title = str(front.get("title", "")).replace('"', "").strip()
        tags = [str(tag).casefold() for tag in front.get("tags", [])]
        cuisine_tag = next((tag for tag in tags if tag in CUISINE_TAGS), None)
        if not title or not cuisine_tag or cuisine_tag == "chinese":
            continue
        ingredients = _section_lines(text, "Ingredients", unordered=True)
        directions = _directions(text)
        prep = _time_value(text, "Prep time")
        cook = _time_value(text, "Cook time")
        if not (4 <= len(ingredients) <= 24 and 2 <= len(directions) <= 12 and cook):
            continue
        record = {
                "title": title,
                "tags": tags,
                "cuisine_tag": cuisine_tag,
                "ingredients_raw": ingredients,
                "directions": directions,
                "prep_minutes": prep,
                "cook_minutes": cook,
                "path": str(path.relative_to(repo)),
                "slug": path.stem,
                "date": front.get("date"),
                "author": front.get("author"),
            }
        if _record_ingredients_are_clean(record):
            records.append(record)
    return records


def _frontmatter(text: str) -> dict[str, Any]:
    if not text.startswith("---\n"):
        return {}
    block = text.split("---", 2)[1]
    result: dict[str, Any] = {}
    for line in block.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        value = value.strip()
        if key.strip() == "tags":
            try:
                result["tags"] = ast.literal_eval(value)
            except (SyntaxError, ValueError):
                result["tags"] = []
        else:
            result[key.strip()] = value.strip('"')
    return result


def _section_lines(text: str, heading: str, unordered: bool = False) -> list[str]:
    match = re.search(rf"(?ms)^## {re.escape(heading)}\s*$\n(.*?)(?=^## |\Z)", text)
    if not match:
        return []
    prefix = r"^-\s+" if unordered else r"^\d+\.\s+"
    return [_clean_markdown(re.sub(prefix, "", line).strip()) for line in match.group(1).splitlines() if re.match(prefix, line)]


def _directions(text: str) -> list[str]:
    match = re.search(r"(?ms)^## Directions\s*$\n(.*?)(?=^## |\Z)", text)
    if not match:
        return []
    block = match.group(1)
    parts = re.findall(r"(?ms)^\d+\.\s+(.*?)(?=^\d+\.\s+|\Z)", block)
    return [_clean_markdown(re.sub(r"\s+", " ", part).strip()) for part in parts if _clean_markdown(part)]


def _clean_markdown(text: str) -> str:
    text = re.sub(r"!\[[^]]*]\([^)]*\)", "", text)
    text = re.sub(r"\[([^]]+)]\([^)]*\)", r"\1", text)
    return re.sub(r"[*_`]", "", text).strip()


def _time_value(text: str, label: str) -> int:
    match = re.search(rf"{re.escape(label)}:\s*([^\n]+)", text, re.I)
    if not match:
        return 0
    value = match.group(1).casefold()
    hours = re.search(r"([\d.]+)\s*(?:hours?|hrs?)", value)
    minutes = re.search(r"(\d+)\s*(?:minutes?|mins?)", value)
    return int(float(hours.group(1)) * 60 if hours else 0) + int(minutes.group(1) if minutes else 0)


def title_key(value: str) -> str:
    ascii_value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().casefold()
    return re.sub(r"[^a-z0-9]+", "", ascii_value)


def match_meal(record: dict[str, Any], meals: list[dict[str, Any]]) -> dict[str, Any] | None:
    source_names = {canonical_ingredient(item).casefold() for item in record["ingredients_raw"] if _ingredient_name(item)}
    best: tuple[float, float, dict[str, Any] | None] = (0, 0, None)
    for meal in meals:
        ratio = SequenceMatcher(None, title_key(record["title"]), title_key(meal.get("strMeal", ""))).ratio()
        if ratio < 0.88:
            continue
        meal_names = {
            canonical_ingredient(str(meal.get(f"strIngredient{i}") or "")).casefold()
            for i in range(1, 21)
            if meal.get(f"strIngredient{i}")
        }
        overlap = len(source_names & meal_names) / max(1, len(source_names | meal_names))
        score = ratio * 0.75 + overlap * 0.25
        if score > best[0] * 0.75 + best[1] * 0.25:
            best = (ratio, overlap, meal)
    ratio, overlap, meal = best
    if meal is None or ratio < 0.90 or overlap < 0.12:
        return None
    return {"meal": meal, "title_similarity": round(ratio, 3), "ingredient_overlap": round(overlap, 3)}


def _ingredient_name(raw: str) -> str:
    text = _clean_markdown(raw).strip().translate(str.maketrans({"С": "C", "с": "c"}))
    if not text or text.casefold().startswith("optional:"):
        return ""
    if "half and half" in text.casefold():
        return "Half And Half"
    text = re.sub(r"\([^)]*\)", " ", text)
    text = re.sub(r"\b(?:bone-in|skin-on|boneless|skinless)\b,?\s*", " ", text, flags=re.I)
    text = re.split(r"[,;]", text, maxsplit=1)[0]
    text = re.sub(r"[¼½¾⅓⅔⅛⅜⅝⅞]", " ", text)
    text = re.sub(r"\b\d+(?:[./-]\d+)*\b", " ", text)
    words = re.findall(r"[A-Za-zÀ-ÿ'-]+", text)
    while words and words[0].casefold() in LEADING_QUANTITY_WORDS | MEASURE_WORDS | {"of", "about", "around"}:
        words.pop(0)
    words = [word for word in words if word.casefold() not in MEASURE_WORDS]
    while words and words[0].casefold() in {"of", "about", "around"}:
        words.pop(0)
    words = [word for word in words if word.casefold() not in PREPARATION_WORDS]
    text = " ".join(words)
    text = re.split(
        r"\b(?:weighing|per person|as needed|to taste|for serving|for frying|of choice|into|plus more|such as|preferably|works best|would be|must be|other stocks|at least|enough|with|heavy sprinkle|that is)\b",
        text,
        maxsplit=1,
        flags=re.I,
    )[0]
    text = re.split(r"\s+or\s+", text, maxsplit=1, flags=re.I)[0]
    text = re.sub(r"\s+or\s+similar$", "", text, flags=re.I)
    text = re.sub(r"\s+", " ", text).strip(" .:-")
    text = re.sub(r"^(?:of|to)\s+", "", text, flags=re.I)
    text = re.sub(r"\s+(?:and|or)$", "", text, flags=re.I)
    if any(phrase in text.casefold() for phrase in EQUIPMENT_PHRASES):
        return ""
    return text


def _record_ingredients_are_clean(record: dict[str, Any]) -> bool:
    suspicious_tokens = {"amount", "enough", "person", "following", "desired", "drippings", "weighing"}
    for raw in record["ingredients_raw"]:
        name = canonical_ingredient(raw)
        if not name:
            continue
        words = re.findall(r"[a-z]+", name.casefold())
        if len(words) > 7 or set(words) & suspicious_tokens:
            return False
    return True


def ingredient_conversion_issues(recipe: dict[str, Any]) -> list[dict[str, str]]:
    issues = []
    patterns = {
        r"\b(?:pcs?|block of|per|whisked to brush)\b": "measurement or preparation text remains",
        r"^(?:rab meat|bone-in|skin-on)$": "ingredient name was truncated",
        r"\b(?:normal sized|about per|or pickled)\b": "serving qualifier remains",
    }
    for level in ("core", "important", "seasoning", "oil"):
        for ingredient in recipe.get("ingredients", {}).get(level, []):
            for pattern, reason in patterns.items():
                if re.search(pattern, ingredient, re.I):
                    issues.append({"ingredient": ingredient, "level": level, "reason": reason})
                    break
    return issues


def canonical_ingredient(raw: str) -> str:
    name = _ingredient_name(raw)
    key = name.casefold()
    key = re.sub(r"^(?:fresh|dried|whole|large|small|medium)\s+", "", key)
    if key in TRANSLATIONS:
        return translate_visible_ingredient(TRANSLATIONS[key])
    singular = key[:-1] if key.endswith("s") and not key.endswith("ss") else key
    if singular in TRANSLATIONS:
        return translate_visible_ingredient(TRANSLATIONS[singular])
    return translate_visible_ingredient(name.title())


def ingredient_info(name: str) -> dict[str, Any]:
    if name == "印度综合香料":
        return {"category": "香料", "aliases": ["Garam Masala", "Chicken Masala"], "substitutes": [], "flavor_profile": ["辛香"]}
    match = classify_ingredient(normalize_ingredient_name(name))
    if match:
        return {key: match.get(key, []) for key in ("category", "aliases", "substitutes", "flavor_profile")}
    translated_entries = WORLD_ZH_TRANSLATION.get("ingredients", {})
    translated_entry = next(
        (entry for entry in translated_entries.values() if isinstance(entry, dict) and entry.get("zh") == name),
        None,
    )
    if translated_entry:
        return {
            "category": translated_entry.get("category", "未分类"),
            "aliases": [translated_entry["source_alias"]] if translated_entry.get("source_alias") else [],
            "substitutes": [],
            "flavor_profile": [],
        }
    for category, translated_names in TRANSLATION_CATEGORIES.items():
        if name in translated_names:
            return {"category": category, "aliases": [], "substitutes": [], "flavor_profile": []}
    lowered = name.casefold()
    tokens = set(re.findall(r"[a-z]+", lowered))
    if tokens & OIL_TOKENS:
        category, flavors = "油脂", ["油润"]
    elif tokens & SEASONING_TOKENS:
        category, flavors = "调味", []
    elif tokens & {"beef", "pork", "chicken", "lamb", "sausage", "sausages", "bacon", "meat", "veal"}:
        category, flavors = "肉类", ["肉香"]
    elif tokens & {"fish", "salmon", "cod", "tuna", "shrimp", "prawn", "prawns", "crab", "clam", "clams", "sardine", "sardines"}:
        category, flavors = "水产", ["鲜"]
    elif tokens & {"rice", "pasta", "flour", "bread", "oat", "oats", "noodle", "noodles", "couscous", "semolina"}:
        category, flavors = "主食", []
    elif tokens & {"milk", "cream", "cheese", "yogurt", "egg", "eggs"}:
        category, flavors = "蛋奶豆制品", []
    elif tokens & {"almond", "almonds", "walnut", "walnuts", "peanut", "peanuts", "seed", "seeds", "cashew", "cashews"}:
        category, flavors = "坚果种子", ["坚果香"]
    elif tokens & {"apple", "apples", "lemon", "lime", "orange", "berry", "berries", "fruit", "coconut", "avocado"}:
        category, flavors = "水果", []
    elif tokens & {"basil", "parsley", "thyme", "rosemary", "mint", "oregano", "cilantro"}:
        category, flavors = "芳香基础", ["草本香"]
    else:
        category, flavors = "蔬菜", []
    return {"category": category, "aliases": [], "substitutes": [], "flavor_profile": flavors}


def select_records(records: list[dict[str, Any]], meals: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    by_cuisine: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        record["mealdb_match"] = match_meal(record, meals)
        record["selection_score"] = (
            100 if record["mealdb_match"] else 0
        ) + min(len(record["ingredients_raw"]), 15) + min(len(record["directions"]), 8) * 2
        by_cuisine[record["cuisine_tag"]].append(record)
    for values in by_cuisine.values():
        values.sort(key=lambda item: (-item["selection_score"], item["title"].casefold()))

    selected: list[dict[str, Any]] = []
    used: set[str] = set()
    for cap in (4, 7, 12, 20):
        for cuisine in sorted(by_cuisine):
            current = sum(item["cuisine_tag"] == cuisine for item in selected)
            for record in by_cuisine[cuisine]:
                if len(selected) >= limit or current >= cap:
                    break
                if record["path"] in used:
                    continue
                selected.append(record)
                used.add(record["path"])
                current += 1
        if len(selected) >= limit:
            break
    return selected[:limit]


def build_recipe(record: dict[str, Any], repo_commit: str, generated_at: str) -> tuple[dict[str, Any], dict[str, Any]]:
    canonical = []
    raw_by_name: dict[str, list[str]] = defaultdict(list)
    for raw in record["ingredients_raw"]:
        name = canonical_ingredient(raw)
        if name and name not in canonical:
            canonical.append(name)
        raw_by_name[name].append(raw)

    levels = {"core": [], "important": [], "seasoning": [], "oil": [], "substitutable": {}}
    title_tokens = set(re.findall(r"[a-z]+", record["title"].casefold()))
    food_candidates = []
    for name in canonical:
        info = ingredient_info(name)
        category = info["category"]
        lowered = name.casefold()
        if category == "油脂":
            levels["oil"].append(name)
        elif category in {"基础调味", "液体调味", "复合调味", "香料", "调味"}:
            levels["seasoning"].append(name)
        else:
            food_candidates.append(name)
            raw_tokens = set(re.findall(r"[a-z]+", " ".join(raw_by_name[name]).casefold()))
            if title_tokens & raw_tokens:
                levels["core"].append(name)
            else:
                levels["important"].append(name)
    if not levels["core"]:
        levels["core"] = food_candidates[:2]
        levels["important"] = [item for item in levels["important"] if item not in levels["core"]]

    match = record.get("mealdb_match")
    references = [
        f"{PUBLIC_DOMAIN_SITE}/{record['slug']}/",
        f"{PUBLIC_DOMAIN_REPO}/blob/{repo_commit}/{record['path']}",
    ]
    evidence_tier = "public_domain_versioned"
    confidence = 0.76
    crosscheck: dict[str, Any] | None = None
    if match:
        meal = match["meal"]
        lookup = f"https://www.themealdb.com/api/json/v1/1/lookup.php?i={meal['idMeal']}"
        references.append(lookup)
        if meal.get("strSource"):
            references.append(meal["strSource"])
        confidence = 0.84 if match["title_similarity"] >= 0.98 and match["ingredient_overlap"] >= 0.2 else 0.81
        evidence_tier = "public_domain_plus_independent_crosscheck"
        crosscheck = {
            "themealdb_id": meal["idMeal"],
            "matched_title": meal["strMeal"],
            "title_similarity": match["title_similarity"],
            "ingredient_overlap": match["ingredient_overlap"],
            "original_source": meal.get("strSource"),
        }

    translated_directions = [translate_visible_method(step) for step in record["directions"]]
    total_minutes = max(10, record["prep_minutes"] + record["cook_minutes"])
    per_step = max(60, math.ceil(total_minutes * 60 / len(translated_directions)))
    actions = [_action(step, per_step) for step in translated_directions]
    recipe = {
        "name": record["title"],
        "aliases": [],
        "ingredients": levels,
        "methods": translated_directions,
        "actions": actions,
        "flow": translated_directions,
        "time_minutes": total_minutes,
        "difficulty": "easy" if total_minutes <= 30 and len(actions) <= 4 else "hard" if total_minutes >= 120 or len(actions) >= 9 else "medium",
        "flavor_profile": [],
        "cuisines": [CUISINE_TAGS[record["cuisine_tag"]]],
        "categories": list(dict.fromkeys(CATEGORY_TAGS[tag] for tag in record["tags"] if tag in CATEGORY_TAGS)) or ["世界菜谱"],
        "source": {
            "type": "public_domain_world_recipe",
            "version": VERSION,
            "license": "Unlicense / public domain",
            "references": references,
            "repository_commit": repo_commit,
            "repository_path": record["path"],
            "source_ingredients": record["ingredients_raw"],
            "source_methods": record["directions"],
            "crosscheck": crosscheck,
        },
        "quality": {
            "verified": False,
            "confidence": confidence,
            "maintenance": {
                "maintained_at": generated_at,
                "version": VERSION,
                "evidence_tier": evidence_tier,
                "license_checked": True,
                "structure_checked": True,
            },
        },
        "ingredient_ontology": {name: ingredient_info(name) for name in canonical},
    }
    reliability = {
        "name": recipe["name"],
        "cuisine": recipe["cuisines"][0],
        "confidence": confidence,
        "evidence_tier": evidence_tier,
        "repository_path": record["path"],
        "ingredient_count": len(canonical),
        "method_count": len(actions),
        "crosscheck": crosscheck,
        "references": references,
    }
    return recipe, reliability


def _action(step: str, seconds: int) -> dict[str, Any]:
    lowered = step.casefold()
    if any(word in lowered for word in ("boil", "fry", "sear", "grill", "broil", "high heat")):
        heat = "high"
    elif any(word in lowered for word in ("simmer", "low heat", "slow cooker")):
        heat = "low"
    elif any(word in lowered for word in ("cook", "bake", "roast", "heat", "steam")):
        heat = "medium"
    else:
        heat = "none"
    heat = {"high": "大火", "low": "小火", "medium": "中火", "none": "无火"}[heat]
    return {"name": step, "time_seconds": seconds, "heat": heat}


def run_import(
    db_path: Path,
    repo: Path,
    mealdb_snapshot: Path,
    limit: int,
    patch_path: Path,
    report_path: Path,
    ontology_path: Path,
    apply: bool,
) -> dict[str, Any]:
    generated_at = datetime.now(timezone.utc).isoformat()
    previous_names: set[str] = set()
    if ontology_path.exists():
        previous_document = json.loads(ontology_path.read_text(encoding="utf-8"))
        previous_names = set(previous_document.get("ingredients", previous_document))
    repo_commit = _repo_commit(repo)
    meals = json.loads(mealdb_snapshot.read_text(encoding="utf-8"))["meals"]
    records = parse_repository(repo)
    selected = select_records(records, meals, limit)
    recipes = []
    reliability = []
    failures = []
    conversion_issues = []
    ontology_patch: dict[str, Any] = {}
    for record in selected:
        recipe, review = build_recipe(record, repo_commit, generated_at)
        result = validate_recipe(recipe)
        if not result["valid"]:
            failures.append({"name": recipe["name"], "errors": result["errors"]})
            continue
        recipe = result["recipe"]
        recipes.append(recipe)
        recipe_conversion_issues = ingredient_conversion_issues(recipe)
        if recipe_conversion_issues:
            conversion_issues.append({"name": recipe["name"], "issues": recipe_conversion_issues})
        reliability.append({
            **review,
            "validation_warnings": result["warnings"],
            "ingredient_conversion_issues": recipe_conversion_issues,
        })
        for name, info in recipe["ingredient_ontology"].items():
            if name not in BUILTIN_INGREDIENT_ONTOLOGY_KEYS:
                ontology_patch[name] = info

    visible_latin_issues = []
    for recipe in recipes:
        for level in ("core", "important", "seasoning", "oil"):
            for value in recipe.get("ingredients", {}).get(level, []):
                if re.search(r"[A-Za-z]", value):
                    visible_latin_issues.append({"name": recipe["name"], "field": f"ingredients.{level}", "value": value})
        for field in ("methods", "flow"):
            for value in recipe.get(field, []):
                if re.search(r"[A-Za-z]", value):
                    visible_latin_issues.append({"name": recipe["name"], "field": field, "value": value})
        for action in recipe.get("actions", []):
            if re.search(r"[A-Za-z]", action.get("name", "")):
                visible_latin_issues.append({"name": recipe["name"], "field": "actions.name", "value": action["name"]})

    patch_document = {
        "generated_at": generated_at,
        "version": VERSION,
        "applied": apply,
        "requested": limit,
        "selected": len(selected),
        "valid": len(recipes),
        "failures": failures,
        "sources": {
            "public_domain_repository": PUBLIC_DOMAIN_REPO,
            "public_domain_commit": repo_commit,
            "public_domain_license": PUBLIC_DOMAIN_LICENSE,
            "themealdb_api_guide": THEMEALDB_API_GUIDE,
            "themealdb_snapshot": str(mealdb_snapshot),
        },
        "recipes": recipes,
    }
    patch_path.parent.mkdir(parents=True, exist_ok=True)
    patch_path.write_text(json.dumps(patch_document, ensure_ascii=False, indent=2), encoding="utf-8")

    ontology_document = {
        "generated_at": generated_at,
        "version": VERSION,
        "ingredients": dict(sorted(ontology_patch.items())),
    }
    ontology_path.parent.mkdir(parents=True, exist_ok=True)
    ontology_path.write_text(json.dumps(ontology_document, ensure_ascii=False, indent=2), encoding="utf-8")

    if apply and recipes:
        backup = report_path.parent / "kitchen_before_world_recipe_import.sqlite"
        if not backup.exists():
            shutil.copy2(db_path, backup)
        INGREDIENT_ONTOLOGY.update(ontology_patch)
        with connect(db_path) as conn:
            conn.execute("PRAGMA foreign_keys = ON")
            for name, info in ontology_patch.items():
                merge_ingredient_ontology(conn, name=name, **info)
                if name in INGREDIENT_CATEGORY_CORRECTIONS:
                    conn.execute(
                        """
                        UPDATE ingredient_ontology
                        SET category = ?
                        WHERE ingredient_id = (SELECT id FROM ingredients WHERE name = ?)
                        """,
                        (INGREDIENT_CATEGORY_CORRECTIONS[name], name),
                    )
            for recipe in recipes:
                import_recipe(conn, recipe)
            translated_source_names = set(WORLD_ZH_TRANSLATION.get("ingredients", {}))
            obsolete_names = (
                (previous_names - set(ontology_patch))
                | KNOWN_OBSOLETE_GENERATED_INGREDIENTS
                | translated_source_names
            )
            for name in obsolete_names:
                conn.execute(
                    """
                    DELETE FROM ingredients
                    WHERE name = ?
                      AND NOT EXISTS (
                        SELECT 1 FROM recipe_ingredients ri WHERE ri.ingredient_id = ingredients.id
                      )
                    """,
                    (name,),
                )
            conn.commit()

    tier_counts = Counter(item["evidence_tier"] for item in reliability)
    cuisine_counts = Counter(item["cuisine"] for item in reliability)
    report = {
        "generated_at": generated_at,
        "version": VERSION,
        "applied": apply,
        "summary": {
            "requested": limit,
            "selected": len(selected),
            "passed": len(recipes),
            "failed": len(failures),
            "success_rate": round(len(recipes) / limit * 100, 2) if limit else 0,
            "cross_checked": tier_counts["public_domain_plus_independent_crosscheck"],
            "single_versioned_source": tier_counts["public_domain_versioned"],
            "cuisines": len(cuisine_counts),
            "ontology_entries_added": len(ontology_patch),
            "ingredient_conversion_issue_recipes": len(conversion_issues),
            "visible_latin_issues": len(visible_latin_issues),
        },
        "source_assessment": {
            "public_domain_repository": {
                "license": "Unlicense / public domain",
                "version_pinned": True,
                "commit": repo_commit,
                "editorial_model": "community contributions with git review history",
                "reliability_limit": "Not an official culinary authority; verified remains false.",
            },
            "themealdb": {
                "official_api_snapshot": True,
                "records_in_snapshot": len(meals),
                "role": "Independent title and ingredient cross-check only",
                "reliability_limit": "Community database; original source links are retained when available.",
            },
        },
        "evidence_tiers": dict(tier_counts),
        "cuisine_distribution": dict(cuisine_counts.most_common()),
        "failures": failures,
        "ingredient_conversion_issues": conversion_issues,
        "visible_latin_issues": visible_latin_issues,
        "recipes": reliability,
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def _repo_commit(repo: Path) -> str:
    import subprocess

    return subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()


def main() -> None:
    parser = argparse.ArgumentParser(description="Import traceable public-domain world recipes.")
    parser.add_argument("--db", type=Path, default=ROOT / "backend" / "kitchen.db")
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--mealdb-snapshot", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=120)
    parser.add_argument("--patch", type=Path, default=ROOT / "backend" / "reports" / "world_recipes_120_patch.json")
    parser.add_argument("--report", type=Path, default=ROOT / "backend" / "reports" / "world_recipe_source_reliability_report.json")
    parser.add_argument("--ontology", type=Path, default=ROOT / "backend" / "data" / "world_ingredient_ontology_patch.json")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    report = run_import(args.db, args.repo, args.mealdb_snapshot, args.limit, args.patch, args.report, args.ontology, args.apply)
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
