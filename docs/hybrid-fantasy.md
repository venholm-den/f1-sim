# Hybrid Fantasy replay

The adaptive three-week blend earned 15,097 points over the 2024–26 season paths. Its 310-point advantage over form depends heavily on 2025. Removing 2025 leaves a loss of 11. Keep this candidate offline for fresh paired lock tests.

| Policy | 2024 | 2025 | 2026 | Total |
|---|---:|---:|---:|---:|
| Form, one week | 4736 | 4792 | 5025 | 14553 |
| Direct, one week | 4919 | 4301 | 5089 | 14309 |
| Hybrid, one week | 4619 | 5182 | 5185 | 14986 |
| Form, three weeks | 4736 | 4954 | 5097 | 14787 |
| Direct, three weeks | 4830 | 4731 | 5132 | 14693 |
| Hybrid, three weeks | 4654 | 5275 | 5168 | 15097 |

The [unified replay](unified-replay.md) supplies identical rolling transfers and six-chip logic. Only the current projection changes. Both benchmark paths at both horizons reproduced every weekend score. All 18 paths passed state continuity, unique holdings, nonnegative cash and terminal round checks. Of the three-week margin over form, 300 points came from the 47 timed weekends, zero from the 13 stage-only weekends and 10 from 11 missing weekends. All paths fall back to form without timing evidence, but earlier choices affect holdings, cash and chips.

## Weights and prediction errors

Use four separate expanding histories for Standard and Sprint drivers and constructors. At each timed origin, forecast form plus a fraction of the difference between [Direct](direct-fantasy.md) and form. Start at 50%. For earlier timed weekends only, calculate the mean squared difference between predictions and the mean product of that difference with actual points minus form. Sum each statistic across weekends, then divide the product sum by the squared difference sum to estimate a least-squares slope. Shrink this slope toward 50% with six pseudo-weekends before clipping to [0,1]. Identical predictors default to equal weight. Update after scoring the current weekend. The timed training history crosses seasons, while team states reset.

Mean absolute error in Fantasy points, equally weighting weekends within each format. The final column shows Direct's share at the last eligible origin for each group.

| Group | Form | Direct | Hybrid | Last weight |
|---|---:|---:|---:|---:|
| Standard drivers (35) | 9.81 | 9.53 | 9.45 | 53% |
| Standard constructors | 16.31 | 15.85 | 15.77 | 62% |
| Sprint drivers (12) | 11.37 | 11.66 | 11.20 | 42% |
| Sprint constructors | 17.49 | 17.20 | 16.78 | 48% |

The archived prices, active flags, lock proxies and later corrections are retrospective. Prior inspection and simulator choices make this exploratory. No scheduled or live changes.

## Reproduction

Use fresh output directories.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.hybrid_fantasy outputs/direct_fantasy/r1 outputs/hybrid_fantasy/r1
.\.venv\Scripts\python.exe -m scripts.hybrid_equal outputs/hybrid_fantasy/r1 outputs/hybrid_fantasy/equal-r1
.\.venv\Scripts\python.exe -m pytest -q tests/test_hybrid_fantasy.py tests/test_unified_replay.py
~~~

Inspect assets.csv for weights, predictions and labels, events.csv for paired scores and replay.json for decisions. The internal replay_input archive maps the simulator slots control and direct to Direct and Hybrid respectively. The fixed comparator maps those slots to Direct and equal. Public tables and decision records use the true model names.

## Fixed blend sensitivity check

After reviewing the adaptive results, I reran the replay with an equal split at every timed origin. The simpler rule scored 15,125 over three-week paths (4,682 / 5,275 / 5,168), gaining 28 over the adaptive blend and 338 over form. Its one-week paths scored 15,074 (4,875 / 5,046 / 5,153). Mean absolute errors were lower than adaptive in every group at 9.42 and 15.73 for Standard drivers and constructors, 11.13 and 16.72 for Sprint. Both benchmarks reproduced their previous scores again.

Prefer a fixed equal mix for the first prospective comparison. The incremental advantage is small and the comparator was added after inspecting these seasons. Keep the adaptive rule offline while collecting independent evidence.
