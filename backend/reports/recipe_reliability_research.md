# Recipe Reliability Research Note

## Scope

This assessment measures whether each recipe record is traceable, structurally complete, ontology-compatible, procedurally interpretable, sufficiently specific, and internally consistent. It does not claim that every recipe is an authoritative or unique traditional formulation.

All records remain `verified: false`. A high confidence value means the stored record is comparatively strong under this model; it is not a food-safety certification or proof of culinary authenticity.

## Research Basis

- W3C PROV-O recommends representing provenance through entities, activities, agents, and qualified relationships. This supports keeping the source dataset and assessment version traceable: https://www.w3.org/TR/prov-o/
- Schema.org Recipe identifies ingredients, instructions, cuisine, category, and time as core machine-readable recipe information: https://schema.org/Recipe
- FoodOn demonstrates why food entities need explicit ontology hierarchy and processing context for traceability and integration: https://www.nature.com/articles/s41538-018-0032-6
- RecipeDB models recipes using ingredients, cooking processes, cuisine, and other structured attributes, while noting that quantities and exact ingredient-process relationships remain difficult extraction problems: https://pmc.ncbi.nlm.nih.gov/articles/PMC7687679/
- The Chinese Cuisine Association describes separate standards for ingredients, cooking processes, dish production, safety, and related concerns. A recipe name alone is therefore insufficient evidence of a standard formulation: https://www.ccas.com.cn/site/content/203981.html

## Scoring Model

| Dimension | Weight | Meaning |
|---|---:|---|
| External provenance | 30% | Strength of recipe-specific authoritative evidence; dataset-only provenance receives 0.25 |
| Schema completeness | 15% | Presence of all required production fields |
| Ingredient ontology | 15% | Proportion of ingredients mapped to the ontology |
| Action mapping | 15% | Proportion of method steps mapped to the action ontology |
| Method specificity | 15% | Penalty for high-frequency template text across the 200-record corpus |
| Internal consistency | 10% | Validation success, including canonical duplicate rules |

Grades are `high >= 0.85`, `medium >= 0.70`, and `limited < 0.70`.

## Recipe-Specific Evidence

- `番茄炒蛋`: National Health Commission dietary material includes `西红柿炒鸡蛋` with tomato and egg quantities. This supports the name alias and core ingredients, but not every method or seasoning in the local record.
- `麻婆豆腐`: The Ministry of Commerce heritage source describes tofu, doubanjiang, fermented black bean, chili, peppercorn, minced beef, and thickening technique. This supports core identity and important process signals.
- `宫保鸡丁`: Ministry of Education and health authority materials identify chicken and peanuts; one also lists cucumber and carrot. The local record still fails import because `葱` and `大葱` collapse to one canonical ingredient within `important`.

No recipe-specific authoritative source was attached to the other records. They are assessed from dataset provenance and internal evidence only, so their confidence is deliberately capped by the provenance component.

## Results

- Source records: 200
- Stored research-assessed recipes: 198
- Validation failures: 2
- Final SQLite recipe count: 205
- Previous seed database: 13 records; 6 same-name records were updated by assessed data and 7 unrelated seed records were retained
- Confidence range: 0.6250 to 0.9250
- Mean confidence: 0.6512
- Grade distribution: 1 high, 25 medium, 174 limited
- External recipe-specific evidence: 3 records, of which 2 were importable

The two rejected records were not changed:

- `鹌鹑蛋红烧肉`: `五花肉` and `猪肉` collapse to canonical `猪肉` in `core`.
- `宫保鸡丁`: `葱` and `大葱` collapse to canonical `葱` in `important`.

## Storage

The existing SQLite schema is unchanged. Imported records use:

- `recipes.source_type = research_assessed_local_dataset`
- `recipes.source_confidence = calculated confidence`
- `raw_json.source` for dataset origin and model version
- `raw_json.quality` for `verified` and `confidence`

Detailed dimensions and evidence URLs remain in `recipe_reliability_report.json`, keyed by recipe name. This avoids presenting research metadata as part of the recipe domain schema while retaining a reproducible audit trail.
