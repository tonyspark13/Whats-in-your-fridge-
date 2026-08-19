from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.app.repository import connect, create_schema, import_seed
from backend.app.services.recipe_import import seed_ingredient_ontology


def main() -> None:
    db_path = ROOT / "backend" / "kitchen.db"
    with connect(db_path) as conn:
        create_schema(conn)
        count = import_seed(conn)
        ontology_count = seed_ingredient_ontology(conn)
    print(f"Initialized {db_path} with {count} recipes and {ontology_count} ontology ingredients")


if __name__ == "__main__":
    main()
