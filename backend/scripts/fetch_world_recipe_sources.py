from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import string
import time
from urllib.request import Request, urlopen


API_TEMPLATE = "https://www.themealdb.com/api/json/v1/1/search.php?f={letter}"
API_GUIDE = "https://www.themealdb.com/docs_api_guide.php"
TERMS_URL = "https://www.themealdb.com/terms_of_use.php"


def fetch_meals(timeout: int = 30) -> dict:
    meals: dict[str, dict] = {}
    failures: list[dict[str, str]] = []
    for letter in string.ascii_lowercase:
        url = API_TEMPLATE.format(letter=letter)
        try:
            request = Request(url, headers={"User-Agent": "RecipeToolboxResearch/1.0"})
            with urlopen(request, timeout=timeout) as response:
                payload = json.load(response)
            for meal in payload.get("meals") or []:
                meals[str(meal["idMeal"])] = meal
        except Exception as exc:
            failures.append({"letter": letter, "url": url, "error": str(exc)})
        time.sleep(0.08)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": {
            "name": "TheMealDB official API",
            "api_guide": API_GUIDE,
            "terms": TERMS_URL,
            "endpoint_template": API_TEMPLATE,
        },
        "meal_count": len(meals),
        "failures": failures,
        "meals": sorted(meals.values(), key=lambda item: (item.get("strMeal") or "").casefold()),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch a reproducible TheMealDB research snapshot.")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("backend/reports/world_recipe_themealdb_snapshot.json"),
    )
    args = parser.parse_args()
    payload = fetch_meals()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"meal_count": payload["meal_count"], "failures": payload["failures"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
