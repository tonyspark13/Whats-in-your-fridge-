from __future__ import annotations

import sqlite3
from typing import Any

from ..repository import import_recipe, merge_ingredient_ontology, upsert_ingredient_ontology
from .llm_client import generate_recipes_with_llm
from .normalization import normalize_ingredient_name
from .ontology import classify_ingredient, ontology_items
from .validation import normalize_recipe_shape, validate_recipe


def seed_ingredient_ontology(conn: sqlite3.Connection) -> int:
    count = 0
    for item in ontology_items():
        upsert_ingredient_ontology(
            conn,
            name=item["name"],
            category=item["category"],
            aliases=item.get("aliases", []),
            substitutes=item.get("substitutes", []),
            flavor_profile=item.get("flavor_profile", []),
        )
        count += 1
    return count


def enrich_recipe_ingredients(recipe: dict[str, Any]) -> dict[str, Any]:
    recipe = normalize_recipe_shape(recipe)
    ingredients = recipe["ingredients"]
    for level in ("core", "important", "seasoning", "oil"):
        normalized: list[str] = []
        seen: set[str] = set()
        for item in ingredients.get(level, []):
            name = normalize_ingredient_name(str(item))
            if name and name not in seen:
                normalized.append(name)
                seen.add(name)
        ingredients[level] = normalized

    substitutions = {}
    for ingredient, values in ingredients.get("substitutable", {}).items():
        name = normalize_ingredient_name(str(ingredient))
        substitutions[name] = []
        for substitute in values:
            substitute_name = normalize_ingredient_name(str(substitute))
            if substitute_name and substitute_name not in substitutions[name]:
                substitutions[name].append(substitute_name)
    ingredients["substitutable"] = substitutions

    for level in ("core", "important", "seasoning", "oil"):
        for item in ingredients.get(level, []):
            info = classify_ingredient(item)
            if info:
                recipe.setdefault("ingredient_ontology", {})[item] = {
                    "category": info["category"],
                    "aliases": info.get("aliases", []),
                    "substitutes": info.get("substitutes", []),
                    "flavor_profile": info.get("flavor_profile", []),
                }
    return recipe


def merge_recipe_ontology(conn: sqlite3.Connection, recipe: dict[str, Any]) -> list[dict[str, Any]]:
    ontology = recipe.get("ingredient_ontology", {})
    ingredients = recipe.get("ingredients", {})
    reports: list[dict[str, Any]] = []
    all_names = set()
    for level in ("core", "important", "seasoning", "oil"):
        all_names.update(ingredients.get(level, []))
    all_names.update(ingredients.get("substitutable", {}).keys())

    for name in sorted(all_names):
        info = ontology.get(name) or classify_ingredient(name) or {}
        report = merge_ingredient_ontology(
            conn,
            name=name,
            category=info.get("category", "未分类"),
            aliases=info.get("aliases", []),
            substitutes=sorted(set(info.get("substitutes", [])).union(ingredients.get("substitutable", {}).get(name, []))),
            flavor_profile=info.get("flavor_profile", []),
        )
        if report["updated"]:
            reports.append(report)
    return reports


def process_generated_recipes(
    conn: sqlite3.Connection,
    names: list[str],
    generated: list[dict[str, Any]],
    dry_run: bool = False,
) -> dict[str, Any]:
    seed_ingredient_ontology(conn)
    imported: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []

    for recipe in generated:
        recipe = enrich_recipe_ingredients(recipe)
        validation = validate_recipe(recipe)
        if validation["valid"]:
            recipe = validation["recipe"]
            if not dry_run:
                merge_recipe_ontology(conn, recipe)
                import_recipe(conn, recipe)
            imported.append({"name": recipe["name"], "recipe": recipe, "validation": validation})
        else:
            failed.append({"name": recipe.get("name", "unknown"), "recipe": recipe, "validation": validation})

    return {
        "dry_run": dry_run,
        "requested": names,
        "imported_count": len(imported),
        "failed_count": len(failed),
        "imported": imported,
        "failed": failed,
    }


def import_recipes_from_names(
    conn: sqlite3.Connection,
    names: list[str],
    dry_run: bool = False,
    model: str | None = None,
) -> dict[str, Any]:
    generated = generate_recipes_with_llm(names, model=model)
    return process_generated_recipes(conn, names, generated, dry_run=dry_run)
