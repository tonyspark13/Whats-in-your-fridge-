# Kitchen Intelligence Toolbox

Personal kitchen workflow management system.

## Offline release

Build a redistributable package that needs no network installation at runtime:

```bash
python3 scripts/build_offline_release.py --version 1.0.0
```

The directory and ZIP archive are written to `dist/`. End users only need
Python 3.9+ and can launch with `start.command` (macOS), `start.bat` (Windows),
or `python3 offline_server.py` (Linux). See `OFFLINE_README.md` for details.

To create a clearly labeled test package containing the current SQLite cooking
records, add `--include-user-data`. This leaves the normal empty release intact:

```bash
python3 scripts/build_offline_release.py --version 1.0.0 --include-user-data
```

The current workspace contains two layers:

- `kitchen-intelligence-toolbox.html`: preserved single-file MVP prototype.
- `backend/` + `frontend/next-app/`: migration target for the formal app.

## Build Order

1. Preserve the HTML prototype as a product reference.
2. Extract recipe seed data into `data/recipes.seed.json`.
3. Add FastAPI + SQLite backend for recipes, sessions, recommendations, meal combinations, and seafood timers.
4. Add a Next.js frontend scaffold that reads from the API and falls back to seed data.
5. Add an offline Recipe Knowledge Base Builder that imports normalized JSONL into SQLite.

## Local Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python scripts/init_db.py
uvicorn app.main:app --reload
```

## Local Frontend

```bash
cd frontend/next-app
npm install
npm run dev
```

Set `NEXT_PUBLIC_KITCHEN_API_URL` if the backend is not running at
`http://127.0.0.1:8000`.

## Validation

The dependency-free backend checks can run now:

```bash
python -m unittest backend.tests.test_scoring
python backend/scripts/init_db.py
```
