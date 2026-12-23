# Qualifying specialist

On the same 36 previously inspected 2025–26 races as the [ensemble](race-ensemble.md), the clearest improvement was in numeric finish error. Keep the specialist offline until fresh validation.

| Model | Order MAE | Numeric finish MAE | Podium Brier |
|---|---:|---:|---:|
| Qualifying order and historical slot rates | 3.27045 | 3.27045 | .061059 |
| Simulation | 3.62904 | 3.46259 | .070700 |
| Ensemble | 3.31768 | 3.19577 | .062028 |
| Specialist | 3.28965 | 3.05787 | .060724 |
| Specialist with conservative ranking | 3.26086 | 3.05787 | .060724 |

Lower is better. Numeric finish error improved by 0.138 positions over the ensemble (95% paired interval 0.086 to 0.192). The podium improvement over the slot model was 0.000335 (−0.004403 to 0.004954). After inspecting the first run, r2 added a conservative ranking that sorts the average of qualifying position and predicted numeric finish, leaving numeric and probability estimates unchanged. Its order improvement over qualifying alone was 0.0096 positions (−0.0301 to 0.0503). Both ranking and podium gains remain uncertain.

## Protocol

Use the existing checksum-pinned November Q and October retirement archives. Start with 77 earlier qualifying races from 2021–24. Before each later event, refit from earlier events only. Update after scoring. For each training row construct its own historical predictors from the preceding five available qualifying races. Rescale past positions for field size. Unseen drivers fall back to current qualifying. Driver code identifies entrants. Calendar order approximates result availability and later corrections may be reflected. Q 2026 round 20 lacks retirement coverage and appears separately under additional. Q 2025 round 1 lacks qualifying archive coverage.

Inputs include qualifying position and its logarithm, simulated finishing and podium forecasts, and prior grid and finish averages relative to current qualifying. The specialist estimates the conditional median offset from qualifying with a smoothed absolute loss and ridge penalty. The avg_finish interface carries this median estimate. A regularised logistic regression estimates podium probability, using a common logit intercept adjustment to preserve three expected podiums. Retirement probabilities pass through unchanged. Numeric scores use complete recorded positions including retirement ranks. Ranking assigns average rank for ties.

For 95% intervals draw 5,000 paired race resamples with seed 20261218. Positive differences in paired.csv favour the control column. These intervals ignore serial dependence, repeated drivers and post-hoc selection. The specialist requires at least 20 prior complete races. Use src.qualifying_specialist.History for repeated predictions, observing only earlier races. The predict convenience function accepts an origin tuple, simulation and qualifying inputs indexed by driver, and earlier frames keyed by year and round. Each earlier frame requires grid_position, actual_position, avg_finish, podium_chance and dnf_chance. No live settings, captures or scheduling were changed.

## Reproduction

Use a new output directory from the main checkout.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.qualifying_specialist outputs/qualifying_specialist/new-study
.\.venv\Scripts\python.exe -m pytest -q tests/test_qualifying_specialist.py tests/test_race_ensemble.py
~~~

[Summary](../outputs/qualifying_specialist/r2/summary.csv) · [Intervals](../outputs/qualifying_specialist/r2/paired.csv) · [Driver estimates](../outputs/qualifying_specialist/r2/predictions.csv) · [Source pins](../outputs/qualifying_specialist/r2/protocol.json)

## Independent 2027 comparison

The optional wrapper runs the [race shadow workflow](race-shadow-2027.md) and adds a separately pinned specialist capture after qualifying. Use the same verified race inbox and a new store. Repeat the command when final results arrive. The historical training snapshot stays fixed through 2026, excluding all 2027 results from fitting. This differs from the rolling historical evaluation.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.qualifying_shadow_2027 outputs/race_inbox_2027 outputs/race_shadow_2027/specialist1
~~~

The wrapper requires the original checksum-pinned qualifying archive in the checkout. It records the specialist forecast only after the base Q capture and before race start. Results already present or a closed window leave a missing forecast marked missed. Capture links and the result digest must match the parent race record. Predicted order is the conservative rank, while numeric finish and podium use the specialist directly. The returned differences compare those three metrics against the simulator, the ensemble and the simple qualifying reference. Negative differences favour the specialist. The 2027 validation panel displays the comparison with the qualifying reference.

The [synthetic native check](../outputs/beta_acceptance/validation-native-b0bebbe3/native.json) used isolated clocks and fixtures across all three race stages and both Fantasy cohorts. It validated presentation and scoring flow only. Keep the rehearsal out of real evidence.
