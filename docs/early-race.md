# Early race forecasts

The new model improves historical finishing order against both the established simulator and five-race form at PRE and FP2. Evaluate the ranking separately in future shadow forecasts. Keep the current live settings.

## Previously inspected 2025–26 races

| Stage | Model | Order MAE | Mean finish MAE | Podium Brier | Retirement Brier |
|---|---|---:|---:|---:|---:|
| PRE (34) | Simulator | 4.221 | 3.963 | .08387 | .12720 |
| PRE | Form | 4.186 | 3.845 | .08372 | .11744 |
| PRE | Early blend | 3.891 | 3.570 | .08122 | .11763 |
| FP2 (28) | Simulator | 4.397 | 3.997 | .08833 | .13264 |
| FP2 | Form | 4.163 | 3.885 | .08501 | .12104 |
| FP2 | Early blend | 3.677 | 3.477 | .08142 | .12148 |

Lower is better. Ranking predicted finishes reduced mean absolute order error by 0.330 positions at PRE (95% paired interval 0.116 to 0.547) and 0.719 at FP2 (0.483 to 0.982) against simulation. Against form the reductions were 0.295 (0.158 to 0.430) and 0.486 (0.326 to 0.639). Resample complete races within each stage 5,000 times with seed 20261218. Serial dependence, repeated drivers and prior inspection limit inference. Stages have different coverage.

Suppressing earlier qualifying increased order error to 4.107 at PRE and 4.013 at FP2. Suppressing the extra FP2 pace feature increased FP2 order error to 3.831 but improved podium Brier to .08045. The underlying FP2 simulator still uses practice. PRE podium gain over simulation is uncertain (Brier delta −.00265, interval −.00742 to +.00223). FP2 podium delta was −.00691 (−.01355 to −.00054). The all-cause retirement model still scores better at both stages (.11439 and .11717).

## Protocol

- Reuse the [stage benchmark](race-stage-benchmark.md) checksum-pinned October simulation and outcome archive. Verify the November qualifying components and FP2 lap files against source hashes. The archive has 61 PRE and 63 FP2 development races, reported separately from the later races. No prospective trials enter this replay.
- For each race, restrict qualifying history to the previous five available qualifying orders, rescaled to the current field. Average those positions with one simulator rank per driver. This supplies a fallback for newcomers. At FP2, assign one-third weight to rank by median time of up to three quickest clean push laps, rescaled for missing drivers. Drivers lacking pace retain the earlier estimate. No target qualifying or practice enters PRE.
- Use 50% estimated grid, 25% simulator and 25% prior form for mean finish. Use the same shares for podium probabilities with estimated grid ranks transformed by exp(−(rank−1)/4) and normalised to three places. The separate retirement estimate uses 75% pooled field incidence over ten earlier scored races and 25% simulation. The coefficients are assumptions. Unknown retirement labels are excluded.
- Race outcomes update form only after all stages of that weekend. The historical benchmark assumes earlier race results were available at each forecast, without reconstructing publication timestamps or subsequent corrections. Driver codes define identity. Historical archive coverage and simulation eligibility constrain the sample.

## Reproduction

Run from the main checkout using a fresh output path and the original local archive.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.early_race outputs/early_race/new-study
.\.venv\Scripts\python.exe -m pytest -q tests/test_early_race.py tests/test_race_stage_benchmark.py
~~~

[Simulator comparisons](../outputs/early_race/r2/paired.csv) · [Form comparisons](../outputs/early_race/r2/vs_form.csv) · [Driver forecasts](../outputs/early_race/r2/predictions.csv) · [Race scores](../outputs/early_race/r2/events.csv) · [Protocol](../outputs/early_race/r2/protocol.json)
