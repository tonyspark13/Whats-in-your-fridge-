import type { CookingSession, RecipeLoadResult, Recommendation, Recipe, SeafoodTimerResult } from "./types";
import seed from "../../../data/recipes.seed.json";

const CONFIGURED_API_BASE = process.env.NEXT_PUBLIC_KITCHEN_API_URL?.replace(/\/$/, "");

function apiUrl(path: string): string {
  if (CONFIGURED_API_BASE) return `${CONFIGURED_API_BASE}${path}`;
  // The packaged offline server serves the UI and API from the same origin.
  // Keep the traditional split-port setup convenient during Next.js development.
  if (typeof window !== "undefined" && ["3000", "3001"].includes(window.location.port)) {
    return `http://127.0.0.1:8000${path}`;
  }
  return path;
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(apiUrl(path), {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {})
    },
    cache: "no-store"
  });
  if (!response.ok) throw new Error(`Kitchen API ${response.status}`);
  return response.json() as Promise<T>;
}

export async function getRecipes(): Promise<RecipeLoadResult> {
  try {
    const payload = await apiFetch<{ recipes: Recipe[] }>("/recipes");
    return { recipes: payload.recipes, mode: "api" };
  } catch (error) {
    return {
      recipes: seed.recipes as unknown as Recipe[],
      mode: "fallback",
      message: error instanceof Error ? error.message : "Kitchen API unavailable"
    };
  }
}

export async function getRecommendations(pantry: string[]): Promise<Recommendation[]> {
  try {
    const payload = await apiFetch<{ recommendations: Recommendation[] }>("/recommendations", {
      method: "POST",
      body: JSON.stringify({ pantry, limit: 10 })
    });
    return payload.recommendations;
  } catch {
    const recipes = seed.recipes as unknown as Recipe[];
    return recipes
      .map((recipe) => ({ recipe, match: localScore(recipe, pantry) }))
      .filter((item) => item.match.matched.length > 0 && item.match.score > 0)
      .sort((a, b) => b.match.score - a.match.score)
      .slice(0, 10);
  }
}

export async function getSeafoodTimer(kind: string, weightGrams: number, method: string): Promise<SeafoodTimerResult> {
  try {
    return await apiFetch<SeafoodTimerResult>("/seafood-timer", {
      method: "POST",
      body: JSON.stringify({ kind, weight_grams: weightGrams, method })
    });
  } catch {
    const base: Record<string, Record<string, number>> = {
      "黄鱼": {"蒸": 12, "煎": 8, "红烧": 14, "煮": 8},
      "带鱼": {"蒸": 10, "煎": 7, "红烧": 12, "煮": 7},
      "鲈鱼": {"蒸": 11, "煎": 9, "红烧": 14, "煮": 8},
      "虾": {"蒸": 5, "煎": 4, "红烧": 6, "煮": 3},
      "螃蟹": {"蒸": 15, "煎": 10, "红烧": 14, "煮": 12},
      "贝类": {"蒸": 6, "煎": 5, "红烧": 7, "煮": 4},
      "海螺": {"蒸": 10, "煎": 8, "红烧": 12, "煮": 8}
    };
    const factor = Math.max(0.7, Math.min(1.7, weightGrams / 600));
    const low = Math.round(base[kind][method] * factor);
    const high = low + (method === "蒸" ? 2 : 3);
    return { kind, weight_grams: weightGrams, method, suggested_minutes: [low, high], flow: ["处理", "擦干/控水", `${method} ${low}-${high}分钟`, "观察熟度", "出锅"] };
  }
}

export async function getSessions(): Promise<CookingSession[]> {
  const payload = await apiFetch<{ sessions: CookingSession[] }>("/sessions");
  return payload.sessions;
}

export async function createSession(record: CookingSession): Promise<number> {
  const payload = await apiFetch<{ id: number }>("/sessions", {
    method: "POST",
    body: JSON.stringify({ record })
  });
  return payload.id;
}

function localScore(recipe: Recipe, pantry: string[]): Recommendation["match"] {
  const pantrySet = new Set(pantry);
  const substitutes = recipe.ingredients.substitutable;
  const matches = (item: string) => pantrySet.has(item) || (substitutes[item] ?? []).some((substitute) => pantrySet.has(substitute));
  const coreHit = recipe.ingredients.core.filter(matches);
  const importantHit = recipe.ingredients.important.filter(matches);
  const missingCore = recipe.ingredients.core.filter((item) => !coreHit.includes(item));
  const missingImportant = recipe.ingredients.important.filter((item) => !importantHit.includes(item));
  const coreRatio = coreHit.length / Math.max(1, recipe.ingredients.core.length);
  const importantRatio = importantHit.length / Math.max(1, recipe.ingredients.important.length);
  const timeMatch = recipe.time_minutes <= 20 ? 10 : recipe.time_minutes <= 45 ? 7 : 4;
  const identityBonus = recipe.ingredients.core.length > 1 && missingCore.length === 0 ? 15 : 0;
  const score = Math.max(0, Math.min(100, Math.round(coreRatio * 50 + importantRatio * 20 + 20 + timeMatch + identityBonus - missingCore.length * 28 - missingImportant.length * 4)));
  return {
    score,
    matched: [...coreHit, ...importantHit],
    missing_core: missingCore,
    missing_important: missingImportant,
    has_all_core: missingCore.length === 0
  };
}
