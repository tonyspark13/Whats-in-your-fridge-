from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .repository import connect, create_schema, import_seed, list_recipes, list_sessions, save_session, search_ingredients
from .services.llm_client import get_llm_config
from .services.normalization import normalize_ingredient_list
from .services.recipe_import import import_recipes_from_names, seed_ingredient_ontology
from .services.scoring import generate_meal_combinations, recommend_recipes
from .services.seafood import seafood_timer
from .services.validation import validate_recipes


DB_PATH = Path(__file__).resolve().parents[1] / "kitchen.db"
logger = logging.getLogger("uvicorn.error")

app = FastAPI(title="Kitchen Intelligence Toolbox API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class RecommendRequest(BaseModel):
    pantry: list[str] = Field(default_factory=list)
    limit: int = 10


class CookingSessionRequest(BaseModel):
    record: dict[str, Any]


class SeafoodTimerRequest(BaseModel):
    kind: str
    weight_grams: int
    method: str


class RecipeImportRequest(BaseModel):
    names: list[str] = Field(min_length=1)
    dry_run: bool = False
    model: Optional[str] = None


class RecipeValidateRequest(BaseModel):
    recipes: list[dict[str, Any]] = Field(min_length=1)


@app.on_event("startup")
def startup() -> None:
    llm_config = get_llm_config()
    logger.info(
        "Kitchen LLM provider=%s base_url=%s model=%s api_key_configured=%s",
        llm_config["provider"],
        llm_config["base_url"],
        llm_config["model"],
        llm_config["has_api_key"],
    )
    with connect(DB_PATH) as conn:
        create_schema(conn)
        if not list_recipes(conn):
            import_seed(conn)
        seed_ingredient_ontology(conn)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/recipes")
def get_recipes() -> dict[str, Any]:
    with connect(DB_PATH) as conn:
        return {"recipes": list_recipes(conn)}


@app.post("/recommendations")
def recommendations(payload: RecommendRequest) -> dict[str, Any]:
    pantry = normalize_ingredient_list(payload.pantry)
    with connect(DB_PATH) as conn:
        recipes = list_recipes(conn)
        history = list_sessions(conn)
    return {"pantry": pantry, "recommendations": recommend_recipes(recipes, pantry, history, payload.limit)}


@app.post("/meal-combinations")
def meal_combinations(payload: RecommendRequest) -> dict[str, Any]:
    pantry = normalize_ingredient_list(payload.pantry)
    with connect(DB_PATH) as conn:
        recipes = list_recipes(conn)
        history = list_sessions(conn)
    return {"pantry": pantry, "combinations": generate_meal_combinations(recipes, pantry, history)}


@app.get("/sessions")
def sessions() -> dict[str, Any]:
    with connect(DB_PATH) as conn:
        return {"sessions": list_sessions(conn)}


@app.post("/sessions")
def create_session(payload: CookingSessionRequest) -> dict[str, Any]:
    with connect(DB_PATH) as conn:
        session_id = save_session(conn, payload.record)
    return {"id": session_id}


@app.post("/seafood-timer")
def seafood_timer_endpoint(payload: SeafoodTimerRequest) -> dict[str, Any]:
    try:
        return seafood_timer(payload.kind, payload.weight_grams, payload.method)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/recipes/import")
def import_recipes(payload: RecipeImportRequest) -> dict[str, Any]:
    names = [name.strip() for name in payload.names if name.strip()]
    if not names:
        raise HTTPException(status_code=400, detail="names must contain at least one non-empty recipe name")
    with connect(DB_PATH) as conn:
        create_schema(conn)
        try:
            return import_recipes_from_names(conn, names, dry_run=payload.dry_run, model=payload.model)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Recipe import failed: {exc}") from exc


@app.post("/recipes/validate")
def validate_recipe_payload(payload: RecipeValidateRequest) -> dict[str, Any]:
    return validate_recipes(payload.recipes)


@app.get("/ingredients/search")
def ingredient_search(q: str = "", limit: int = 20) -> dict[str, Any]:
    with connect(DB_PATH) as conn:
        create_schema(conn)
        seed_ingredient_ontology(conn)
        return {"query": q, "ingredients": search_ingredients(conn, q, limit)}
