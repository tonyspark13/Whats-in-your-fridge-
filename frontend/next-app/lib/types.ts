export type Recipe = {
  name: string;
  cuisines: string[];
  categories: string[];
  ingredients: {
    core: string[];
    important: string[];
    substitutable: Record<string, string[]>;
    seasoning: string[];
    oil: string[];
  };
  ingredient_ontology?: Record<string, {
    category?: string;
    aliases?: string[];
    substitutes?: string[];
    flavor_profile?: string[];
  }>;
  methods: string[];
  actions: Array<{
    name: string;
    time_seconds?: number;
    heat?: string;
  }>;
  flow: string[];
  time_minutes: number;
  difficulty: "easy" | "medium" | "hard" | string;
  flavor_profile: string[];
  source?: {
    type?: string;
    origin?: string | null;
    version?: string | null;
    confidence?: number;
  };
  quality?: {
    verified?: boolean;
    confidence?: number;
  };
};

export type Recommendation = {
  recipe: Recipe;
  match: {
    score: number;
    matched: string[];
    missing_core: string[];
    missing_important: string[];
    has_all_core: boolean;
  };
};

export type SeafoodTimerResult = {
  kind: string;
  weight_grams: number;
  method: string;
  suggested_minutes: [number, number];
  flow: string[];
};

export type CookingSession = {
  id?: number;
  cooked_at?: string;
  name: string;
  method: string;
  servings?: string;
  rating?: number;
  improvement?: string;
  pantry?: string[];
  ingredients?: string[];
  flow?: string[];
  source?: "recipe" | "diy";
  recipe_confidence?: number;
};

export type RecipeLoadResult = {
  recipes: Recipe[];
  mode: "api" | "fallback";
  message?: string;
};
