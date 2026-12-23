# Race stage benchmark

Use [r2 paired scores](../outputs/race_stage_benchmark/r2/paired.csv), [race rows](../outputs/race_stage_benchmark/r2/events.csv) and [checksums](../outputs/race_stage_benchmark/r2/protocol.json). Discard the exploratory r1 comparison. Some PRE forecasts preceded the previous race's score, so r2 freezes comparator history through round 18 of 2026 for all trial captures.

## Historical results

The October retirement archive contains 299 replay stage-races. The table uses only its 99 previously seen diagnostic stage-races. Development scores remain separate. Stages have different race coverage. Lower scores are better.

| Stage | Races | Order MAE simulation / form | Podium Brier simulation / form | Retirement Brier simulation / all-cause v2 |
|---|---:|---:|---:|---:|
| PRE | 34 | 4.221 / 4.186 | .08387 / .08372 | .12720 / .11439 |
| FP2 | 28 | 4.397 / 4.163 | .08833 / .08501 | .13264 / .11717 |
| Q | 37 | 3.765 / 4.293 | .07183 / .08789 | .13588 / .12051 |

The Q simulation improved on form by 0.528 positions (95% paired bootstrap interval 0.287 to 0.775) and .01606 podium Brier (.00746 to .02488). PRE and FP2 differences for these two scores span zero. The all-cause model improved retirement Brier across stages but worsened Q order MAE by 0.033. Evaluate risk separately before changing simulated race outcomes.

## Prospective captures

The seven scored simulation captures from suite b06312af were made before the race. The new form and shrinkage comparisons were designed afterwards. They provide retrospective diagnostics only.

| Stage | Captures | Order MAE simulation / form | Podium Brier simulation / form | Retirement Brier simulation / shrinkage |
|---|---:|---:|---:|---:|
| PRE | 2 | 4.727 / 3.136 | .07128 / .08939 | .12682 / .11773 |
| FP2 | 2 | 2.864 / 3.136 | .07748 / .08939 | .12442 / .11777 |
| Q | 3 | 3.152 / 3.515 | .07220 / .09372 | .12829 / .11926 |

The Q qualifying-order benchmark had order MAE 3.182 and podium Brier .15152. Its retirement scores reuse simulation probabilities. No candidate qualifies for promotion.

## Method

- Verify pinned archive reports and predictions. Match prospective forecast and result checksums and recompute three scores against the pinned trial report. Compare identical driver outcomes within each race. The older historical simulator and newer trial simulator remain separate.
- Order MAE ranks average finish with midranks for ties. Finish MAE uses average finish directly. Both use recorded result order including numeric positions assigned to retirees. Running MAE restricts finish error to known non-retirements. Podium Brier uses all drivers. Retirement Brier omits unknown labels. Historical retirement labels follow the archived classification policy. Trial labels follow saved score packets. Pooled probabilities are scored once, which can differ from averaging seed scores.
- Prior form uses up to five earlier scored races, mean position per driver with field midpoint for newcomers, and podium counts plus two uniform pseudo-races. Redistribute missing podium mass equally across the current roster. Field retirement prevalence uses ten earlier scored races with a 12% cold start. Driver codes identify entrants. Gaps in the archive remain gaps. Trial comparators use fixed historical data only.
- Shrinkage keeps finish and podium predictions intact and uses 25% simulation risk plus 75% prior field risk. Use this as a recalibration diagnostic only. The weights are assumptions.
- Average driver losses per race, then average paired race differences. Intervals use 5,000 whole-race bootstrap samples per stage with seed 20261218 for at least five races. Repeated drivers, temporal dependence and multiple comparisons limit interpretation.

## Reproduce

Use a new output directory in the main checkout. No network or scheduler access is required.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.race_stage_benchmark outputs/race_stage_benchmark/new-run
.\.venv\Scripts\python.exe -m pytest -q tests/test_race_stage_benchmark.py
~~~
