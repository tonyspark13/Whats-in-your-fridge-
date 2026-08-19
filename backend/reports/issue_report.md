# Production Recipe Ingestion Issue Report

- Generated at: 2026-08-18T15:46:05.544057+00:00
- Total recipes: 200
- Raw schema passed: 200
- Dry-run import success: 198
- Dry-run import failed: 2
- Ontology coverage: 100.0%
- Action type coverage: 100.0%
- Structured action mapping coverage: 100.0%

## Current Import Data Flow

1. `scripts/import_local_recipes.py` loads a JSON array or `{ recipes: [...] }` object.
2. `backend.app.services.local_recipe_import.import_local_recipes` seeds ingredient ontology, normalizes raw recipes, validates them, and optionally writes to SQLite.
3. `normalize_local_recipe` converts source fields into the frozen internal recipe schema: `name`, `ingredients`, `methods`, `actions`, `flow`, `time_minutes`, `difficulty`, and `flavor_profile`.
4. `validation.validate_recipe` checks required internal fields, ingredient levels, action fields, duplicate ingredients, and flow.
5. `ontology.classify_ingredient` provides in-memory canonical ingredient coverage; `recipe_import.merge_recipe_ontology` and `repository.import_recipe` handle storage when not in dry-run mode.
6. `/recipes/import` is a separate API path for LLM generation from recipe names and is not the right entry point for this local production JSON file.

## File Placement

- New source file: `backend/recipes_200_production_cleaned.json`
- Generated reports: `backend/reports/`
- Recommended dry-run command: `python scripts/import_local_recipes.py --file backend/recipes_200_production_cleaned.json --db /tmp/recipe_ingestion_200_cleaned.db --report backend/reports/recipe_import_report_200_cleaned_full.json --ontology-report backend/reports/ontology_coverage_report.json --missing-candidates backend/reports/missing_ingredient_candidates_raw_pipeline.json --dry-run`

## Issue Classification

- **D. data quality issue: Duplicate canonical ingredients within a level** - 2 recipe(s) failed the canonical duplicate rule: 鹌鹑蛋红烧肉, 宫保鸡丁.
- **D. data quality issue: Repeated method actions** - 98.99% of action instances are repeated.
- **D. data quality issue: Duplicate name or alias signals** - Duplicate records or alias collisions were detected.

## Data Quality Summary

- Duplicate names: 0
- Duplicate aliases: 0
- Name/alias collisions: 1
- Action repeated ratio: 98.99%
- Action ontology coverage: 13/13
- Structured action signatures: 22
- Normalized primary-action entropy: 0.7817
- Top repeated actions:
  - 处理主料并完成切配、腌制或预处理: 129
  - 根据菜品特点进行煎炒、爆香或加热烹调: 129
  - 加入调味料调整风味，完成收汁或出锅: 129
  - 主料切配并完成预处理: 33
  - 锅中爆香葱姜并煸炒主料: 33
  - 加入调味料和适量水炖煮收汁: 33
  - 处理主料并完成基础调味: 14
  - 水开后入锅蒸至熟透: 14
  - 出锅后淋汁或撒葱花: 14
  - 准备隔夜米饭并切配配料: 6

## Next Step Suggestions

- Keep `ingredient_mapping_patch.json` with this ingestion run; it records how the previous missing ingredients are now covered.
- Review high-frequency method actions to decide which are acceptable shared cooking patterns versus generated templates.
- Keep this file in `backend/` or move future production fixtures to a dedicated backend fixture directory with the same CLI input path pattern.
