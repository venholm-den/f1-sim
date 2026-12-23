# Adaptive weighting with the five-point Final Fix buffer

The joint rule tied 5,432 in 2026. It gained 33 in 2024 and 144 in 2025 for 15,490 across all seasons. None of the variants reached 5,500. All seasons have been inspected, so these results are exploratory.

| Direct weight | 2024 | 2025 | 2026 | 2026 driver MAE | 2026 constructor MAE |
|---|---:|---:|---:|---:|---:|
| Original adaptive | 4,701 | 5,180 | 5,432 | 10.850 | 15.654 |
| Recent | 4,712 | 5,254 | 5,354 | 10.827 | 15.538 |
| Same event | 4,701 | 5,227 | 5,348 | 10.847 | 15.617 |
| Per asset | 4,642 | 5,314 | 5,309 | 10.984 | 15.611 |
| Joint | 4,734 | 5,324 | 5,432 | 10.895 | 15.636 |

Only rounds 17–22 had timed forecasts in 2026. The joint rule gained 17 over those weekends (0, +20, +58, +14, −62, −13). Its carried team cost 17 in the Abu Dhabi fallback. All 17 untimed rounds used the previous form policy. The recent rule achieved the lowest mean absolute error on both asset classes and lost 78 points, illustrating the difference between point-estimate accuracy and team selection.

## Method

Every forecast uses earlier timed observations from the same weekend format and asset class. The model estimates a slope from form toward Direct, using mean cross-products per weekend. It regularizes toward a 50/50 blend using six times mean weighted disagreement energy as the penalty. Weights are clipped to [0, 1]. Recent gives observations a half-life of six matched weekends. Same event triples the influence of matching event names as a proxy for venue. A renamed event or venue change can break that proxy. Per asset shrinks the individual slope toward the pooled slope. Joint combines all three adjustments.

The replay keeps three-week proposals, opening-week selection and the +5 post-qualifying hurdle. All 71 control decisions matched the prior archive and all 115 policy rounds in 2026 passed independent scoring. The [source timing limitations](audit-fantasy-2026.md) still apply.

To reproduce, use the existing virtual environment from the main checkout with a fresh output directory.

```powershell
.\.venv\Scripts\python.exe -m scripts.weight55 outputs/weight55/check
.\.venv\Scripts\python.exe -m pytest -q tests/test_weight55.py
```

For each policy, join [Direct weights](../outputs/weight55/r1/weights.csv) to [asset observations](../outputs/hybrid_fantasy/r1/assets.csv) on year, round, kind and code. Compute MAE across 2026 assets by kind using form + weight × (Direct − form), with the archived hybrid as control.

[Annual scores](../outputs/weight55/r1/annual.csv) · [All rounds](../outputs/weight55/r1/events.csv)
