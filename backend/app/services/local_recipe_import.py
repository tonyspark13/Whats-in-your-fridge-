from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any

from ..repository import import_recipe
from .normalization import normalize_ingredient_name
from .ontology import classify_ingredient
from .recipe_import import merge_recipe_ontology, seed_ingredient_ontology
from .validation import INGREDIENT_LEVELS, normalize_recipe_shape, validate_recipe


LOCAL_RECIPE_SCHEMA_VERSION = "2026-08-18.local.v1"
DEFAULT_BATCH_SIZE = 500


@dataclass(frozen=True)
class RecipeIngredientsSchema:
    core: list[str] = field(default_factory=list)
    important: list[str] = field(default_factory=list)
    seasoning: list[str] = field(default_factory=list)
    oil: list[str] = field(default_factory=list)
    substitutable: dict[str, list[str]] = field(default_factory=dict)


@dataclass(frozen=True)
class RecipeActionSchema:
    name: str
    time_seconds: int
    heat: str


@dataclass(frozen=True)
class RecipeSourceSchema:
    type: str = "local_file"
    origin: str | None = None
    version: str = LOCAL_RECIPE_SCHEMA_VERSION


@dataclass(frozen=True)
class RecipeQualitySchema:
    verified: bool = False
    confidence: float = 1.0


@dataclass(frozen=True)
class RecipeSchema:
    name: str
    ingredients: RecipeIngredientsSchema
    methods: list[str]
    actions: list[RecipeActionSchema]
    flow: list[str]
    time_minutes: int
    difficulty: str
    flavor_profile: list[str]
    cuisines: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    source: RecipeSourceSchema = field(default_factory=RecipeSourceSchema)
    quality: RecipeQualitySchema = field(default_factory=RecipeQualitySchema)


def stable_recipe_schema() -> dict[str, Any]:
    return {
        "schema_version": LOCAL_RECIPE_SCHEMA_VERSION,
        "required_fields": [
            "name",
            "ingredients",
            "methods",
            "actions",
            "flow",
            "time_minutes",
            "difficulty",
            "flavor_profile",
        ],
        "ingredients": {level: "list[str]" for level in INGREDIENT_LEVELS} | {"substitutable": "dict[str, list[str]]"},
        "action": {"name": "str", "time_seconds": "int", "heat": "str"},
        "source": {"type": "str", "origin": "str | null", "version": "str | null"},
        "quality": {"verified": "bool", "confidence": "float"},
    }


def load_raw_recipes(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        recipes = data.get("recipes")
    else:
        recipes = data
    if not isinstance(recipes, list):
        raise ValueError("Local recipe file must contain a JSON array or an object with a recipes array")
    if len(recipes) > DEFAULT_BATCH_SIZE:
        raise ValueError(f"Local import supports up to {DEFAULT_BATCH_SIZE} recipes per run")
    if not all(isinstance(item, dict) for item in recipes):
        raise ValueError("Every local recipe must be a JSON object")
    return recipes


def import_local_recipes(
    conn: sqlite3.Connection,
    raw_recipes: list[dict[str, Any]],
    source_file: Path | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    if len(raw_recipes) > DEFAULT_BATCH_SIZE:
        raise ValueError(f"Local import supports up to {DEFAULT_BATCH_SIZE} recipes per run")

    seed_ingredient_ontology(conn)
    seen_names: set[str] = set()
    imported: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []
    warning_records: list[dict[str, Any]] = []
    duplicate_names: list[str] = []
    empty_ingredient_records: list[dict[str, Any]] = []
    ingredient_audit = audit_raw_ingredients(raw_recipes)

    for index, raw_recipe in enumerate(raw_recipes, start=1):
        raw_name = str(raw_recipe.get("name") or raw_recipe.get("title") or "").strip()
        if not raw_name:
            failed.append(_failed_record(index, "unknown", ["name is required"], raw_recipe))
            continue
        name = _normalize_name(raw_name)
        raw_diagnostics = inspect_raw_ingredients(raw_recipe)
        if raw_diagnostics["empty_fields"] or raw_diagnostics["empty_items"]:
            empty_ingredient_records.append({"index": index, "name": name, **raw_diagnostics})
        if name in seen_names:
            duplicate_names.append(name)
            failed.append(_failed_record(index, name, [f"duplicate recipe name: {name}"], raw_recipe))
            continue
        seen_names.add(name)

        try:
            recipe, normalization_warnings = normalize_local_recipe(raw_recipe, source_file=source_file)
        except Exception as exc:
            failed.append(_failed_record(index, name, [str(exc)], raw_recipe))
            continue

        validation = validate_recipe(recipe)
        warnings = normalization_warnings + validation.get("warnings", [])
        if warnings:
            warning_records.append({"index": index, "name": name, "warnings": warnings})
        if validation["valid"]:
            recipe = validation["recipe"]
            if not dry_run:
                merge_recipe_ontology(conn, recipe)
                import_recipe(conn, recipe)
            imported.append({"index": index, "name": recipe["name"], "recipe": recipe, "validation": {**validation, "warnings": warnings}})
        else:
            failed.append(
                {
                    "index": index,
                    "name": name,
                    "recipe": recipe,
                    "validation": {**validation, "warnings": warnings},
                }
            )

    ingredient_coverage = _ingredient_coverage(imported)
    ontology_coverage = _ontology_coverage(imported)
    return {
        "mode": "dry_run" if dry_run else "commit",
        "schema_version": LOCAL_RECIPE_SCHEMA_VERSION,
        "schema": stable_recipe_schema(),
        "source_file": str(source_file) if source_file else None,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total_recipes": len(raw_recipes),
        "success": len(imported),
        "failed": len(failed),
        "ingredient_coverage": ingredient_coverage,
        "ontology_coverage": ontology_coverage,
        "all_input_ontology_coverage": ingredient_audit["ontology_coverage"],
        "canonical_ingredient_coverage": {
            "raw_ingredients": ingredient_audit["raw_ingredients"],
            "canonical_ingredients": ingredient_audit["canonical_ingredients"],
            "unique_canonical_ingredients": len(ingredient_audit["canonical_counts"]),
            "rate": ingredient_audit["canonical_coverage_rate"],
        },
        "missing_ingredient_candidates": ingredient_audit["missing_ingredient_candidates"],
        "validation_warnings": warning_records,
        "duplicate_recipes": sorted(set(duplicate_names)),
        "empty_ingredient_records": empty_ingredient_records,
        "failed_records": failed,
        "imported": imported,
        "failures": failed,
    }


def normalize_local_recipe(raw_recipe: dict[str, Any], source_file: Path | None = None) -> tuple[dict[str, Any], list[str]]:
    warnings: list[str] = []
    name = _normalize_name(str(raw_recipe.get("name") or raw_recipe.get("title") or ""))
    if not name:
        raise ValueError("name is required")

    ingredients = _normalize_ingredients(raw_recipe.get("ingredients", {}))
    raw_methods = raw_recipe.get("methods") or raw_recipe.get("method")
    actions, action_warnings = _normalize_actions(
        raw_recipe.get("actions") or raw_recipe.get("steps") or _method_steps(raw_methods),
        methods=_method_texts(raw_methods),
        time_minutes=_positive_int(raw_recipe.get("time_minutes") or raw_recipe.get("cook_time_minutes"), default=30),
    )
    warnings.extend(action_warnings)
    flow = _string_list(raw_recipe.get("flow"))
    if not flow and actions:
        flow = [action["name"] for action in actions]
        warnings.append("derived flow from actions")

    recipe = RecipeSchema(
        name=name,
        cuisines=_string_list(raw_recipe.get("cuisines") or raw_recipe.get("cuisine")),
        categories=_string_list(raw_recipe.get("categories") or raw_recipe.get("category")),
        ingredients=RecipeIngredientsSchema(**ingredients),
        methods=_method_texts(raw_methods),
        actions=[RecipeActionSchema(**action) for action in actions],
        flow=flow,
        time_minutes=_positive_int(raw_recipe.get("time_minutes") or raw_recipe.get("cook_time_minutes"), default=30),
        difficulty=str(raw_recipe.get("difficulty") or "medium").strip() or "medium",
        flavor_profile=_string_list(raw_recipe.get("flavor_profile") or raw_recipe.get("flavors")),
        source=_recipe_source(raw_recipe, source_file),
        quality=_recipe_quality(raw_recipe),
    )
    normalized = asdict(recipe)
    return enrich_local_recipe(normalize_recipe_shape(normalized)), warnings


def enrich_local_recipe(recipe: dict[str, Any]) -> dict[str, Any]:
    ingredients = recipe["ingredients"]

    substitutions: dict[str, list[str]] = {}
    for ingredient, substitutes in ingredients.get("substitutable", {}).items():
        canonical = normalize_ingredient_name(str(ingredient))
        normalized_substitutes = _dedupe_normalized(substitutes)
        if canonical and normalized_substitutes:
            substitutions[canonical] = normalized_substitutes
    ingredients["substitutable"] = substitutions

    ontology: dict[str, dict[str, Any]] = {}
    for level in INGREDIENT_LEVELS:
        for ingredient in ingredients.get(level, []):
            info = classify_ingredient(ingredient)
            if info:
                ontology[ingredient] = {
                    "category": info["category"],
                    "aliases": info.get("aliases", []),
                    "substitutes": info.get("substitutes", []),
                    "flavor_profile": info.get("flavor_profile", []),
                }
    recipe["ingredient_ontology"] = ontology
    return recipe


def _recipe_source(raw_recipe: dict[str, Any], source_file: Path | None) -> RecipeSourceSchema:
    raw_source = raw_recipe.get("source", {})
    if isinstance(raw_source, dict):
        source_type = str(raw_source.get("type") or "local_file")
        origin = raw_source.get("origin")
        version = raw_source.get("version")
    else:
        source_type = str(raw_source or "local_file")
        origin = None
        version = raw_recipe.get("version")
    if origin is None and source_file:
        origin = str(source_file)
    return RecipeSourceSchema(
        type=source_type,
        origin=str(origin) if origin is not None else None,
        version=str(version or LOCAL_RECIPE_SCHEMA_VERSION),
    )


def _recipe_quality(raw_recipe: dict[str, Any]) -> RecipeQualitySchema:
    raw_quality = raw_recipe.get("quality", {})
    if not isinstance(raw_quality, dict):
        raw_quality = {}
    raw_source = raw_recipe.get("source", {})
    if not isinstance(raw_source, dict):
        raw_source = {}
    confidence = raw_quality.get("confidence", raw_source.get("confidence", 1.0))
    try:
        parsed_confidence = float(confidence)
    except (TypeError, ValueError):
        parsed_confidence = 1.0
    return RecipeQualitySchema(
        verified=bool(raw_quality.get("verified", False)),
        confidence=parsed_confidence,
    )


def _normalize_ingredients(raw: Any) -> dict[str, Any]:
    if isinstance(raw, list):
        return {
            "core": _normalize_preserving_duplicates(_ingredient_names(raw)),
            "important": [],
            "seasoning": [],
            "oil": [],
            "substitutable": {},
        }
    if not isinstance(raw, dict):
        raise ValueError("ingredients must be an object or array")

    ingredients = {
        "core": _normalize_preserving_duplicates(_ingredient_names(raw.get("core") or raw.get("essential") or [])),
        "important": _normalize_preserving_duplicates(_ingredient_names(raw.get("important") or raw.get("optional") or [])),
        "seasoning": _normalize_preserving_duplicates(_ingredient_names(raw.get("seasoning") or [])),
        "oil": _normalize_preserving_duplicates(_ingredient_names(raw.get("oil") or [])),
        "substitutable": {},
    }
    substitutions = raw.get("substitutable") or raw.get("substitutions") or {}
    if isinstance(substitutions, dict):
        for ingredient, values in substitutions.items():
            canonical = normalize_ingredient_name(str(ingredient))
            normalized_values = _dedupe_normalized(_ingredient_names(values))
            if canonical and normalized_values:
                ingredients["substitutable"][canonical] = normalized_values
    return ingredients


def _normalize_actions(raw: Any, methods: list[str] | None = None, time_minutes: int = 30) -> tuple[list[dict[str, Any]], list[str]]:
    if not isinstance(raw, list):
        raise ValueError("actions must be an array")
    warnings: list[str] = []
    actions: list[dict[str, Any]] = []
    if not raw:
        method_name = (methods or ["cook"])[0]
        warnings.append("derived default action from methods and time_minutes")
        return [{"name": str(method_name), "time_seconds": max(60, int(time_minutes) * 60), "heat": "none"}], warnings
    for index, item in enumerate(raw, start=1):
        if isinstance(item, str):
            actions.append({"name": item.strip(), "time_seconds": 60, "heat": "none"})
            warnings.append(f"defaulted action {index} time_seconds and heat")
            continue
        if not isinstance(item, dict):
            raise ValueError(f"actions[{index}] must be an object or string")
        name = str(item.get("name") or item.get("title") or item.get("action") or item.get("step") or "").strip()
        if not name:
            name = f"step {index}"
            warnings.append(f"defaulted actions[{index}].name")
        actions.append(
            {
                "name": name,
                "time_seconds": _action_time_seconds(item),
                "heat": str(item.get("heat") or "none").strip() or "none",
            }
        )
    return actions, warnings


def _method_steps(raw_methods: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_methods, list) or not raw_methods:
        return []
    return raw_methods if all(isinstance(item, dict) and "action" in item for item in raw_methods) else []


def _method_texts(raw_methods: Any) -> list[str]:
    if not isinstance(raw_methods, list):
        return _string_list(raw_methods)
    texts: list[str] = []
    for item in raw_methods:
        if isinstance(item, dict):
            text = str(item.get("action") or item.get("name") or item.get("title") or "").strip()
        else:
            text = str(item).strip()
        if text:
            texts.append(text)
    return texts


def _action_time_seconds(item: dict[str, Any]) -> int:
    if item.get("duration_minutes") is not None:
        return _positive_int(item.get("duration_minutes"), default=1) * 60
    return _positive_int(item.get("time_seconds") or item.get("seconds"), default=60)


def _ingredient_names(items: Any) -> list[str]:
    if items is None:
        return []
    if isinstance(items, (str, dict)):
        items = [items]
    if not isinstance(items, list):
        return []
    names: list[str] = []
    for item in items:
        if isinstance(item, str):
            name = item
        elif isinstance(item, dict):
            name = str(item.get("name") or item.get("ingredient") or "")
        else:
            name = str(item)
        if name.strip():
            names.append(name.strip())
    return names


def inspect_raw_ingredients(raw_recipe: dict[str, Any]) -> dict[str, Any]:
    ingredients = raw_recipe.get("ingredients", {})
    empty_fields: list[str] = []
    empty_items: list[dict[str, Any]] = []
    raw_count = 0
    canonical_count = 0
    if not isinstance(ingredients, dict):
        return {"empty_fields": ["ingredients"], "empty_items": [], "raw_count": 0, "canonical_count": 0}
    for level in INGREDIENT_LEVELS:
        values = ingredients.get(level)
        if not values:
            empty_fields.append(level)
            continue
        if isinstance(values, str):
            values = [values]
        if not isinstance(values, list):
            empty_items.append({"level": level, "value": values, "reason": "not a list"})
            continue
        for value in values:
            raw_count += 1
            text = str(value).strip()
            if not text:
                empty_items.append({"level": level, "value": value, "reason": "empty ingredient"})
                continue
            if normalize_ingredient_name(text):
                canonical_count += 1
    return {
        "empty_fields": empty_fields,
        "empty_items": empty_items,
        "raw_count": raw_count,
        "canonical_count": canonical_count,
    }


def audit_raw_ingredients(raw_recipes: list[dict[str, Any]]) -> dict[str, Any]:
    raw_ingredients = 0
    canonical_ingredients = 0
    mapped_ingredients = 0
    canonical_counts: dict[str, int] = {}
    missing_counts: dict[str, int] = {}

    for raw_recipe in raw_recipes:
        ingredients = raw_recipe.get("ingredients", {})
        if not isinstance(ingredients, dict):
            continue
        for level in INGREDIENT_LEVELS:
            for name in _ingredient_names(ingredients.get(level)):
                raw_ingredients += 1
                canonical = normalize_ingredient_name(name)
                if not canonical:
                    continue
                canonical_ingredients += 1
                canonical_counts[canonical] = canonical_counts.get(canonical, 0) + 1
                if classify_ingredient(canonical):
                    mapped_ingredients += 1
                else:
                    missing_counts[canonical] = missing_counts.get(canonical, 0) + 1

    return {
        "raw_ingredients": raw_ingredients,
        "canonical_ingredients": canonical_ingredients,
        "canonical_counts": canonical_counts,
        "canonical_coverage_rate": round(canonical_ingredients / raw_ingredients, 4) if raw_ingredients else 0.0,
        "ontology_coverage": {
            "total_ingredients": canonical_ingredients,
            "mapped_ingredients": mapped_ingredients,
            "unmapped_ingredients": sorted(missing_counts),
            "rate": round(mapped_ingredients / canonical_ingredients, 4) if canonical_ingredients else 0.0,
        },
        "missing_ingredient_candidates": [
            {"name": name, "count": count}
            for name, count in sorted(missing_counts.items(), key=lambda item: (-item[1], item[0]))
        ],
    }


def _dedupe_normalized(items: list[str]) -> list[str]:
    seen: set[str] = set()
    normalized: list[str] = []
    for item in items:
        canonical = normalize_ingredient_name(str(item))
        if canonical and canonical not in seen:
            normalized.append(canonical)
            seen.add(canonical)
    return normalized


def _normalize_preserving_duplicates(items: list[str]) -> list[str]:
    return [canonical for item in items if (canonical := normalize_ingredient_name(str(item)))]


def _string_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if not isinstance(value, list):
        return [str(value).strip()] if str(value).strip() else []
    return [str(item).strip() for item in value if str(item).strip()]


def _positive_int(value: Any, default: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return parsed if parsed > 0 else default


def _normalize_name(name: str) -> str:
    return " ".join(name.strip().split())


def _failed_record(index: int, name: str, errors: list[str], raw_recipe: dict[str, Any]) -> dict[str, Any]:
    return {
        "index": index,
        "name": name,
        "recipe": raw_recipe,
        "validation": {
            "valid": False,
            "errors": errors,
            "warnings": [],
        },
    }


def _iter_imported_ingredients(imported: list[dict[str, Any]]) -> list[str]:
    ingredients: list[str] = []
    for item in imported:
        levels = item.get("recipe", {}).get("ingredients", {})
        for level in INGREDIENT_LEVELS:
            ingredients.extend(str(value) for value in levels.get(level, []))
    return ingredients


def _ingredient_coverage(imported: list[dict[str, Any]]) -> dict[str, Any]:
    total = 0
    normalized = 0
    unique: set[str] = set()
    for ingredient in _iter_imported_ingredients(imported):
        total += 1
        canonical = normalize_ingredient_name(ingredient)
        if canonical:
            normalized += 1
            unique.add(canonical)
    return {
        "total_ingredients": total,
        "normalized_ingredients": normalized,
        "unique_normalized_ingredients": len(unique),
        "rate": round(normalized / total, 4) if total else 0.0,
    }


def _ontology_coverage(imported: list[dict[str, Any]]) -> dict[str, Any]:
    total = 0
    mapped = 0
    unmapped: set[str] = set()
    for ingredient in _iter_imported_ingredients(imported):
        total += 1
        if classify_ingredient(ingredient):
            mapped += 1
        else:
            unmapped.add(ingredient)
    return {
        "total_ingredients": total,
        "mapped_ingredients": mapped,
        "unmapped_ingredients": sorted(unmapped),
        "rate": round(mapped / total, 4) if total else 0.0,
    }
