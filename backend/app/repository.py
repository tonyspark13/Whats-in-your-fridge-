from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Optional


BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = BACKEND_ROOT / "kitchen.db"
DEFAULT_SEED_PATH = PROJECT_ROOT / "data" / "recipes.seed.json"


def connect(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        PRAGMA foreign_keys = ON;

        CREATE TABLE IF NOT EXISTS recipes (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          name TEXT NOT NULL UNIQUE,
          difficulty TEXT NOT NULL,
          time_minutes INTEGER NOT NULL,
          source_type TEXT NOT NULL,
          source_confidence REAL NOT NULL,
          raw_json TEXT NOT NULL,
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS recipe_taxonomy (
          recipe_id INTEGER NOT NULL,
          kind TEXT NOT NULL,
          value TEXT NOT NULL,
          FOREIGN KEY(recipe_id) REFERENCES recipes(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS ingredients (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          name TEXT NOT NULL UNIQUE,
          normalized_name TEXT NOT NULL,
          group_name TEXT
        );

        CREATE TABLE IF NOT EXISTS ingredient_ontology (
          ingredient_id INTEGER PRIMARY KEY,
          category TEXT NOT NULL,
          flavor_profile TEXT NOT NULL DEFAULT '[]',
          notes TEXT,
          FOREIGN KEY(ingredient_id) REFERENCES ingredients(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS ingredient_aliases (
          ingredient_id INTEGER NOT NULL,
          alias TEXT NOT NULL UNIQUE,
          FOREIGN KEY(ingredient_id) REFERENCES ingredients(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS ingredient_global_substitutions (
          ingredient_id INTEGER NOT NULL,
          substitute_id INTEGER NOT NULL,
          relation TEXT NOT NULL DEFAULT 'general',
          FOREIGN KEY(ingredient_id) REFERENCES ingredients(id) ON DELETE CASCADE,
          FOREIGN KEY(substitute_id) REFERENCES ingredients(id) ON DELETE CASCADE,
          UNIQUE(ingredient_id, substitute_id, relation)
        );

        CREATE TABLE IF NOT EXISTS recipe_ingredients (
          recipe_id INTEGER NOT NULL,
          ingredient_id INTEGER NOT NULL,
          level TEXT NOT NULL,
          FOREIGN KEY(recipe_id) REFERENCES recipes(id) ON DELETE CASCADE,
          FOREIGN KEY(ingredient_id) REFERENCES ingredients(id) ON DELETE CASCADE,
          UNIQUE(recipe_id, ingredient_id, level)
        );

        CREATE TABLE IF NOT EXISTS ingredient_substitutions (
          recipe_id INTEGER NOT NULL,
          ingredient_name TEXT NOT NULL,
          substitute_name TEXT NOT NULL,
          FOREIGN KEY(recipe_id) REFERENCES recipes(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS recipe_actions (
          recipe_id INTEGER NOT NULL,
          step_order INTEGER NOT NULL,
          name TEXT NOT NULL,
          time_seconds INTEGER,
          heat TEXT,
          FOREIGN KEY(recipe_id) REFERENCES recipes(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS cooking_sessions (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          recipe_id INTEGER,
          name TEXT NOT NULL,
          method TEXT NOT NULL,
          servings TEXT,
          rating REAL,
          improvement TEXT,
          raw_json TEXT NOT NULL,
          cooked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY(recipe_id) REFERENCES recipes(id) ON DELETE SET NULL
        );

        CREATE INDEX IF NOT EXISTS idx_recipe_taxonomy_value ON recipe_taxonomy(value);
        CREATE INDEX IF NOT EXISTS idx_recipe_ingredients_level ON recipe_ingredients(level);
        CREATE INDEX IF NOT EXISTS idx_ingredient_aliases_alias ON ingredient_aliases(alias);
        """
    )
    conn.commit()


def upsert_ingredient(conn: sqlite3.Connection, name: str, group_name: Optional[str] = None) -> int:
    conn.execute(
        "INSERT OR IGNORE INTO ingredients(name, normalized_name, group_name) VALUES (?, ?, ?)",
        (name, name, group_name),
    )
    row = conn.execute("SELECT id FROM ingredients WHERE name = ?", (name,)).fetchone()
    return int(row["id"])


def upsert_ingredient_ontology(
    conn: sqlite3.Connection,
    name: str,
    category: str,
    aliases: Optional[list[str]] = None,
    substitutes: Optional[list[str]] = None,
    flavor_profile: Optional[list[str]] = None,
    notes: Optional[str] = None,
) -> int:
    return merge_ingredient_ontology(conn, name, category, aliases, substitutes, flavor_profile, notes)["ingredient_id"]


def merge_ingredient_ontology(
    conn: sqlite3.Connection,
    name: str,
    category: str = "未分类",
    aliases: Optional[list[str]] = None,
    substitutes: Optional[list[str]] = None,
    flavor_profile: Optional[list[str]] = None,
    notes: Optional[str] = None,
) -> dict[str, Any]:
    ingredient_id = upsert_ingredient(conn, name, category)
    existing = conn.execute(
        "SELECT category, flavor_profile, notes FROM ingredient_ontology WHERE ingredient_id = ?",
        (ingredient_id,),
    ).fetchone()
    existing_flavor = json.loads(existing["flavor_profile"] or "[]") if existing else []
    merged_flavor = sorted(set(existing_flavor).union(flavor_profile or []))
    final_category = existing["category"] if existing and existing["category"] != "未分类" else category
    final_notes = notes if notes is not None else (existing["notes"] if existing else None)

    conn.execute(
        """
        INSERT INTO ingredient_ontology(ingredient_id, category, flavor_profile, notes)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(ingredient_id) DO UPDATE SET
          category = excluded.category,
          flavor_profile = excluded.flavor_profile,
          notes = excluded.notes
        """,
        (ingredient_id, final_category, json.dumps(merged_flavor, ensure_ascii=False), final_notes),
    )
    added_aliases: list[str] = []
    for alias in aliases or []:
        if alias and alias != name:
            before = conn.total_changes
            conn.execute(
                "INSERT OR IGNORE INTO ingredient_aliases(ingredient_id, alias) VALUES (?, ?)",
                (ingredient_id, alias),
            )
            if conn.total_changes > before:
                added_aliases.append(alias)
    added_substitutes: list[str] = []
    for substitute in substitutes or []:
        if not substitute or substitute == name:
            continue
        substitute_id = upsert_ingredient(conn, substitute)
        before = conn.total_changes
        conn.execute(
            """
            INSERT OR IGNORE INTO ingredient_global_substitutions(ingredient_id, substitute_id, relation)
            VALUES (?, ?, 'general')
            """,
            (ingredient_id, substitute_id),
        )
        if conn.total_changes > before:
            added_substitutes.append(substitute)
    conn.commit()
    return {
        "ingredient_id": ingredient_id,
        "name": name,
        "created": existing is None,
        "category": final_category,
        "added_aliases": added_aliases,
        "added_substitutes": added_substitutes,
        "added_flavors": sorted(set(merged_flavor) - set(existing_flavor)),
        "updated": existing is None or bool(added_aliases or added_substitutes or sorted(set(merged_flavor) - set(existing_flavor))),
    }


def import_recipe(conn: sqlite3.Connection, recipe: dict[str, Any]) -> int:
    source = recipe.get("source", {})
    if not isinstance(source, dict):
        source = {}
    quality = recipe.get("quality", {})
    if not isinstance(quality, dict):
        quality = {}
    source_confidence = quality.get("confidence", source.get("confidence", 0))
    conn.execute(
        """
        INSERT INTO recipes(name, difficulty, time_minutes, source_type, source_confidence, raw_json)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(name) DO UPDATE SET
          difficulty = excluded.difficulty,
          time_minutes = excluded.time_minutes,
          source_type = excluded.source_type,
          source_confidence = excluded.source_confidence,
          raw_json = excluded.raw_json,
          updated_at = CURRENT_TIMESTAMP
        """,
        (
            recipe["name"],
            recipe.get("difficulty", "medium"),
            int(recipe.get("time_minutes", 30)),
            source.get("type", "unknown"),
            float(source_confidence or 0),
            json.dumps(recipe, ensure_ascii=False),
        ),
    )
    recipe_id = int(conn.execute("SELECT id FROM recipes WHERE name = ?", (recipe["name"],)).fetchone()["id"])

    conn.execute("DELETE FROM recipe_taxonomy WHERE recipe_id = ?", (recipe_id,))
    conn.execute("DELETE FROM recipe_ingredients WHERE recipe_id = ?", (recipe_id,))
    conn.execute("DELETE FROM ingredient_substitutions WHERE recipe_id = ?", (recipe_id,))
    conn.execute("DELETE FROM recipe_actions WHERE recipe_id = ?", (recipe_id,))

    for kind, values in (("cuisine", recipe.get("cuisines", [])), ("category", recipe.get("categories", [])), ("method", recipe.get("methods", [])), ("flavor", recipe.get("flavor_profile", []))):
        for value in values:
            conn.execute(
                "INSERT INTO recipe_taxonomy(recipe_id, kind, value) VALUES (?, ?, ?)",
                (recipe_id, kind, value),
            )

    ingredients = recipe.get("ingredients", {})
    for level, values in (("core", ingredients.get("core", [])), ("important", ingredients.get("important", [])), ("seasoning", ingredients.get("seasoning", [])), ("oil", ingredients.get("oil", []))):
        for value in values:
            ingredient_id = upsert_ingredient(conn, value)
            conn.execute(
                "INSERT OR IGNORE INTO recipe_ingredients(recipe_id, ingredient_id, level) VALUES (?, ?, ?)",
                (recipe_id, ingredient_id, level),
            )

    for ingredient_name, substitutes in ingredients.get("substitutable", {}).items():
        for substitute_name in substitutes:
            upsert_ingredient(conn, substitute_name)
            conn.execute(
                "INSERT INTO ingredient_substitutions(recipe_id, ingredient_name, substitute_name) VALUES (?, ?, ?)",
                (recipe_id, ingredient_name, substitute_name),
            )

    for index, action in enumerate(recipe.get("actions", []), start=1):
        conn.execute(
            "INSERT INTO recipe_actions(recipe_id, step_order, name, time_seconds, heat) VALUES (?, ?, ?, ?, ?)",
            (recipe_id, index, action["name"], action.get("time_seconds"), action.get("heat")),
        )
    conn.commit()
    return recipe_id


def import_seed(conn: sqlite3.Connection, seed_path: Path = DEFAULT_SEED_PATH) -> int:
    data = json.loads(seed_path.read_text(encoding="utf-8"))
    recipes = data.get("recipes", [])
    for recipe in recipes:
        import_recipe(conn, recipe)
    return len(recipes)


def list_recipes(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT raw_json FROM recipes ORDER BY name").fetchall()
    return [json.loads(row["raw_json"]) for row in rows]


def search_ingredients(conn: sqlite3.Connection, query: str = "", limit: int = 20) -> list[dict[str, Any]]:
    pattern = f"%{query.strip()}%"
    if query.strip():
        rows = conn.execute(
            """
            SELECT DISTINCT i.id, i.name, i.normalized_name, COALESCE(o.category, i.group_name, '未分类') AS category,
                   COALESCE(o.flavor_profile, '[]') AS flavor_profile, o.notes
            FROM ingredients i
            LEFT JOIN ingredient_ontology o ON o.ingredient_id = i.id
            LEFT JOIN ingredient_aliases a ON a.ingredient_id = i.id
            WHERE i.name LIKE ? OR i.normalized_name LIKE ? OR a.alias LIKE ?
            ORDER BY i.name
            LIMIT ?
            """,
            (pattern, pattern, pattern, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT i.id, i.name, i.normalized_name, COALESCE(o.category, i.group_name, '未分类') AS category,
                   COALESCE(o.flavor_profile, '[]') AS flavor_profile, o.notes
            FROM ingredients i
            LEFT JOIN ingredient_ontology o ON o.ingredient_id = i.id
            ORDER BY i.name
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    results: list[dict[str, Any]] = []
    for row in rows:
        aliases = [
            item["alias"]
            for item in conn.execute("SELECT alias FROM ingredient_aliases WHERE ingredient_id = ? ORDER BY alias", (row["id"],)).fetchall()
        ]
        substitutes = [
            item["name"]
            for item in conn.execute(
                """
                SELECT s.name
                FROM ingredient_global_substitutions gs
                JOIN ingredients s ON s.id = gs.substitute_id
                WHERE gs.ingredient_id = ?
                ORDER BY s.name
                """,
                (row["id"],),
            ).fetchall()
        ]
        results.append(
            {
                "name": row["name"],
                "normalized_name": row["normalized_name"],
                "category": row["category"],
                "aliases": aliases,
                "substitutes": substitutes,
                "flavor_profile": json.loads(row["flavor_profile"] or "[]"),
                "notes": row["notes"],
            }
        )
    return results


def save_session(conn: sqlite3.Connection, session: dict[str, Any]) -> int:
    recipe_id = None
    if session.get("name"):
        row = conn.execute("SELECT id FROM recipes WHERE name = ?", (session["name"],)).fetchone()
        recipe_id = int(row["id"]) if row else None
    cur = conn.execute(
        """
        INSERT INTO cooking_sessions(recipe_id, name, method, servings, rating, improvement, raw_json)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            recipe_id,
            session.get("name", "未命名烹饪记录"),
            session.get("method", ""),
            session.get("servings"),
            session.get("rating"),
            session.get("improvement"),
            json.dumps(session, ensure_ascii=False),
        ),
    )
    conn.commit()
    return int(cur.lastrowid)


def list_sessions(conn: sqlite3.Connection, limit: int = 100) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT id, cooked_at, raw_json FROM cooking_sessions ORDER BY cooked_at DESC, id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [
        {
            **json.loads(row["raw_json"]),
            "id": int(row["id"]),
            "cooked_at": row["cooked_at"],
        }
        for row in rows
    ]
