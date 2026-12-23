# Qualifying calibration experiment

Run from the main checkout with a new output directory.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.q_grid_calibration outputs/q_grid_calibration/r4
.\.venv\Scripts\python.exe -m pytest -q tests/test_q_grid_calibration.py tests/test_race_stage_benchmark.py
~~~

The [stage benchmark](race-stage-benchmark.md) compares the older simulation with form. This companion study uses the no_direct_or_long_run Q arm in the November tyre audit. Its finish metric evaluates the absolute error of predicted mean positions against recorded positions, including numeric retirement ranks. The stage benchmark also evaluates the ordering obtained by sorting predictions. These metrics differ.

## Historical replay

The simulator and grid inputs come from 114 matched races verified against the pinned audit manifest. Fit on 77 races from 2021–24, using the first 20 for initial history. At each subsequent development race, estimate win, podium and top-ten rates from earlier races by qualifying slot. Split the combined mass of slots outside the first ten equally across the remaining cars to preserve field totals. Select grid weights on a 0.05 increment grid by minimising average race finish MAE and mean squared error across the three probability thresholds separately. Freeze both weights and the historical slot rates at the end of 2024.

The resulting estimates weight qualifying position at 50% for finish and historical slot rates at 45% for probabilities. The retirement adjustment separately adds the development mean residual of 8.41 percentage points. Only 759 of 774 later driver outcomes have known retirement labels. The grid comparison keeps retirement risk unchanged.

| 37 later races in 2025–26 | Finish MAE | Podium Brier | Threshold RPS | Retirement Brier |
|---|---:|---:|---:|---:|
| Simulator | 3.4404 | 0.07132 | 0.09103 | 0.12920 |
| Qualifying order and slot rates | 3.2951 | 0.06287 | 0.08393 | 0.12920 |
| Calibrated | 3.1949 | 0.06309 | 0.08264 | 0.11956 |

Lower is better. The finish improvement over simulation was 0.246 positions with a paired race bootstrap 95% interval from 0.138 to 0.354 (10,000 resamples, seed 42). Historical slot rates alone narrowly beat calibration on podium Brier. A fixed 12.77% retirement probability from development scored 0.11952, marginally better than calibration. This suggests the retirement improvement mainly corrects the overall rate. The study provides little support for better individual risk rankings.

## Reanalysis of later captures

The three additional Q forecasts for 2026 rounds 21–23 were frozen before their races. Calibration was applied retrospectively after results were known. No training outcome or replay event overlaps these three captures. Finish MAE improved from 3.0125 to 2.9215 and podium Brier from 0.07220 to 0.07170. Threshold RPS worsened from 0.07441 to 0.07684. Keep the finish adjustment separate from the probability and retirement changes in any future validation. None of these inspected results establish prospective uplift.

[Race scores](../outputs/q_grid_calibration/r4/events.csv) · [Paired differences](../outputs/q_grid_calibration/r4/paired.csv) · [Capture reanalysis](../outputs/q_grid_calibration/r4/capture_reanalysis.csv) · [Parameters](../outputs/q_grid_calibration/r4/model.json)
