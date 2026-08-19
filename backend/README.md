# Kitchen Intelligence Backend

Local backend for the Kitchen Intelligence Toolbox.

## Setup

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python scripts/init_db.py
uvicorn app.main:app --reload
```

The API will expose:

- `GET /health`
- `GET /recipes`
- `POST /recommendations`
- `POST /meal-combinations`
- `GET /sessions`
- `POST /sessions`
- `POST /seafood-timer`
- `POST /recipes/import`
- `POST /recipes/validate`
- `GET /ingredients/search`

## Knowledge Base Builder

Use `scripts/build_recipe_kb.py` to import normalized JSONL files:

```bash
python scripts/build_recipe_kb.py ../data/new-recipes.jsonl
```

Each line should be one normalized recipe object using the schema in
`frontend/docs/architecture.md`.

The API importer uses an LLM when `OPENAI_API_KEY` is available:

```bash
curl -X POST http://127.0.0.1:8000/recipes/import \
  -H 'Content-Type: application/json' \
  -d '{"names":["番茄炒鸡蛋","红烧排骨"],"dry_run":true}'
```

Use `dry_run: true` to inspect generated and validated recipes before writing
them to SQLite.

## Batch Import 20 Recipes

Use the 20-recipe seed file first:

```bash
python scripts/batch_import_recipes.py ../data/recipe_seed_20.json --dry-run --model gpt-5.5 --batch-size 3
python scripts/batch_import_recipes.py ../data/recipe_seed_20.json --model gpt-5.5 --batch-size 3
```

The script performs:

```text
recipe name -> LLM import -> validation -> dry-run review -> SQLite insert
```

The LLM importer keeps the final recipe schema unchanged, but generates in two
shorter stages internally:

```text
recipe names -> skeleton JSON -> enrichment JSON -> final recipe JSON
```

Use `--request-timeout` or `KITCHEN_LLM_REQUEST_TIMEOUT_SECONDS` to tune the
per-request timeout. HTTP 524 failures are retried as the original batch first,
then as half-size batches, then as single recipes.

It writes an import report to `data/recipe_import_report_20.json` with:

- imported recipes
- failed recipes
- structured generation errors
- new ingredients
- updated ontology

## LLM Provider Configuration

Use `.env.example` as the configuration template.

- `OPENAI_API_KEY`: required for real imports.
- `OPENAI_MODEL`: defaults to `gpt-4.1-mini`.
- `OPENAI_BASE_URL`: defaults to `https://api.openai.com/v1`.
- `KITCHEN_LLM_REQUEST_TIMEOUT_SECONDS`: defaults to `180`.

The recipe importer uses OpenAI-compatible chat completions:

- Base URLs such as `https://api.example.com/v1` call
  `https://api.example.com/v1/chat/completions`.
- Full endpoint URLs ending in `/chat/completions` are also accepted.
- The request uses `messages`, and the response parser reads
  `choices[0].message.content`.
