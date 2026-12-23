# Stage-specific race ensemble

This offline candidate combines separate predictions for mean finish, podium and all-cause retirement. The live race simulator and source-pinned cohorts are unchanged. These choices reuse previously inspected results.

## Matched historical races

Lower scores are better. Order MAE ranks predicted finishes first. Finish MAE uses the numeric prediction directly. Brier scores average squared probability errors per driver, then average races equally. Retirement excludes unknown labels.

| Stage | Model | Order MAE | Finish MAE | Podium Brier | Retirement Brier |
|---|---|---:|---:|---:|---:|
| PRE (34) | Simulation | 4.221 | 3.963 | .08387 | .12720 |
| PRE | Ensemble | 3.891 | 3.570 | .08122 | .11439 |
| FP2 (28) | Simulation | 4.397 | 3.997 | .08833 | .13264 |
| FP2 | Ensemble | 3.677 | 3.477 | .08045 | .11717 |
| Q (36) | Simulation | 3.629 | 3.463 | .07070 | .13154 |
| Q | Qualifying order and historical slot probabilities | 3.270 | 3.270 | .06106 | .13154 |
| Q | Ensemble | 3.318 | 3.196 | .06203 | .11723 |

PRE and FP2 match the earlier blend on finish. FP2 omits the extra pace adjustment for podium, improving its Brier from .08142 to .08045. The PRE podium advantage over simulation remains uncertain. The 95% interval for simulation minus ensemble is −.00223 to +.00742. At Q the simpler qualifying baseline has lower order error and podium Brier, while the calibrated mean gives better numeric finish predictions. Keep both comparators for future validation.

The gains over simulation combine known components. They cannot establish fresh accuracy. Results cover 98 stage observations with overlapping races. Comparisons use 5,000 race-level paired bootstrap draws per stage with seed 20261218. In paired.csv each delta is comparator minus ensemble. Positive values favour the ensemble.

## Construction

- [Early forecasts](early-race.md) provide PRE and FP2 estimates from earlier race form and up to five earlier qualifying orders. Only FP2 uses current practice. Race outcomes enter history after all stages for a weekend have been predicted. Historical race availability assumes earlier results were known at the next cutoff.
- [Q calibration](q-grid-calibration.md) supplies a 50% blend of qualifying and simulator finish estimates. Podium uses 45% historical slot rates and 55% simulation. The first ten slot counts and nine pooled remaining podiums come from 77 races in 2021–24. The Q simulation comparison uses the November no-direct-or-long-run arm. Early stages use the October established simulation.
- [Retirement benchmark](race-stage-benchmark.md) supplies all-cause v2 risk alone. Holding the finish and podium outputs fixed avoids degrading them with a different simulator. These marginal probabilities do not define a joint race simulation. If the risk forecast is missing, the separately scored fallback uses 25% simulation risk and 75% prior field risk, fixed at .127688 for Q without supplied form. Fallback Brier is .11763 PRE, .12148 FP2 and .12246 Q. Track fallback separately from full coverage.
- The two pinned archives agree on all matched Q driver identities, positions and retirement labels. The retirement archive lacks Q 2026 round 20 and the calibration archive lacks Q 2025 round 1. Excluding both leaves 36 matched Q races. No prospective trial outcomes enter this run.

## Reproduction

Run in the main checkout using a fresh output directory.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.race_ensemble outputs/race_ensemble/new-study
.\.venv\Scripts\python.exe -m pytest -q tests/test_race_ensemble.py tests/test_early_race.py tests/test_q_grid_calibration.py tests/test_race_stage_benchmark.py
~~~

[Summary](../outputs/race_ensemble/r2/summary.csv) · [Paired results](../outputs/race_ensemble/r2/paired.csv) · [Driver forecasts](../outputs/race_ensemble/r2/predictions.csv) · [Source hashes and coverage](../outputs/race_ensemble/r2/protocol.json)
