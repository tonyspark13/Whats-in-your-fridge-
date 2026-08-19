# Kitchen Intelligence Toolbox Architecture

## Current Migration Target

The existing `kitchen-intelligence-toolbox.html` remains the product prototype.
The backend introduces durable local storage and normalized recipe data.

```text
Browser UI
  -> FastAPI
    -> SQLite
      -> recipes
      -> ingredients
      -> recipe_ingredients
      -> recipe_actions
      -> cooking_sessions
```

## Recipe Schema

```json
{
  "name": "番茄炒鸡蛋",
  "cuisines": ["家常菜"],
  "categories": ["家常菜", "炒"],
  "ingredients": {
    "core": ["番茄", "鸡蛋"],
    "important": ["葱"],
    "substitutable": {
      "葱": ["洋葱", "韭菜", "蒜苗"]
    },
    "seasoning": ["盐", "糖"],
    "oil": ["食用油"]
  },
  "methods": ["炒"],
  "actions": [
    {"name": "炒蛋", "time_seconds": 90, "heat": "中火"}
  ],
  "flow": ["备料", "炒蛋", "炒番茄", "混合", "调味", "出锅"],
  "time_minutes": 10,
  "difficulty": "easy",
  "flavor_profile": ["酸甜", "鲜"],
  "source": {"type": "manual_seed", "confidence": 1}
}
```

## Builder Pipeline

```text
Recipe Source
  -> LLM Extraction
  -> Schema Validation
  -> Ingredient Normalization
  -> Deduplication
  -> SQLite Import
  -> Local Recommendation
```

Runtime recommendations should use local DB queries and rule-based scoring.
LLM calls belong in the offline builder, not in every recommendation request.

## Phase 2 API

- `POST /recipes/import`: accepts recipe names, calls the LLM import service,
  validates normalized JSON, and writes valid recipes to SQLite unless
  `dry_run` is true.
- `POST /recipes/validate`: validates normalized recipes without importing.
- `GET /ingredients/search`: searches ingredient name, alias, category,
  substitutions, and flavor profile.
