# Pre-lock archive comparison

This diagnostic estimates Grand Prix qualifying order, race pace and race outcomes from practice. It runs offline and has no activation path. The 2024–26 archive has already informed other studies. Later seasons here are chronological checks on inspected data. Real prospective validation still requires fresh frozen forecasts.

## Replay design

- Select the latest eligible FP3 or FP2 on a standard weekend, or FP1 on a Sprint weekend. Using FP1 alone on Sprints keeps GP qualifying predictions independent of the Sprint grid. The archive supplies a proxy deadline 15 minutes before qualifying or the Sprint. The timed group requires a terminal session status and consistent UTC clock before this proxy. Stage-only records lack timing proof. Neither group establishes the original publication time of feed corrections or a verified Fantasy lock.
- Use five earlier races for baseline pace and the 30 preceding race results for retirement history, starting the library in 2022. No target GP qualifying or race classification enters forecasting. All five arms must score on the same race entrants. Incomplete Q positions or different Q entrants exclude qualifying error alone. The skip log and Q audit are in the protocol.
- Run each arm with 1,000 draws for each of 42, 123 and 777. Average errors across seeds within a weekend, then weight each weekend equally. Annual groups show direction over time. Races supply the sample size.
- The control uses the replay engine with its standard practice inputs. Recent Q reranks the predicted GP grid by averaging five copies of the practice estimate with one scaled rank per available qualifying classification from the last five race weekends. A missing prior Q gives no vote. Single pace blends current and historical gaps once using practice quality. Retirement estimates all-cause risk with distance-based classification. Grid band adds partial pooling and earlier starting-third offsets to retirement, scaled by estimated grid confidence. Candidates run independently against control.
- Qualifying MAE compares the predicted grid to GP Q classification before grid penalties. Pace MAE measures rank error on matched drivers with at least five clean GP laps and at least ten such drivers. Race-derived pace is an imperfect proxy affected by strategy and survival. Finish MAE compares expected position to classification. Loss adds top-ten Brier to finish MAE. DNF Brier uses known statuses. Lower is better throughout.

## Reproduction

~~~powershell
.\.venv\Scripts\python.exe -m scripts.prelock_archive --workspace "$env:LOCALAPPDATA/RaceWorkbench" --output outputs/prelock_archive/new-run
~~~

[Summary](../outputs/prelock_archive/r2/summary.csv) · [Annual](../outputs/prelock_archive/r2/annual.csv) · [Weekends](../outputs/prelock_archive/r2/events.csv) · [Seed scores](../outputs/prelock_archive/r2/seeds.csv) · [Evidence](../outputs/prelock_archive/r2/protocol.json)

Use r2 for the complete comparison. The preliminary r1 run lacked direct pace scoring and used event names for target retirement context. Its script was revised during execution, so disregard its code digest and results.

## Results

65 of 71 weekends scored across 975,000 simulations. Two lacked race records, two lacked terminal status, and two had coverage conflicts. Keep the 16 stage-only weekends separate from the timed results below.

| Timed metric | Standard control → candidate | Sprint control → candidate |
|---|---:|---:|
| Recent Q qualifying rank error | 4.465 → 3.563 (34) | 5.624 → 4.397 (11) |
| Recent Q race loss | 4.058 → 3.989 (37) | 4.495 → 4.382 (12) |
| Single pace rank error | 3.569 → 3.482 (36) | 3.789 → 3.790 (12) |
| Retirement DNF Brier | .10068 → .09581 (37) | .10262 → .09849 (12) |
| Grid band DNF Brier | .10068 → .09623 (37) | .10262 → .09896 (12) |

Prior Q is the strongest qualifying candidate. Its race loss improved 1.69% and 2.51% respectively, yet Sprint win Brier rose from .04674 to .04710. In 2026 alone only four timed standard races and one timed Sprint scored. Both 2026 groups improved qualifying but slightly worsened race loss. Single pace worsened standard finish error. Retirement beat grid band on DNF Brier, with uncertainty spanning zero on Sprints. Retain the control and test prior Q prospectively before any rollout.

For [95% paired intervals](../outputs/prelock_archive/r2/intervals.csv), run the following on a fresh study folder after the replay. The script resamples whole weekends 10,000 times with seed 20261216. Negative differences favour the candidate. Overlapping prior histories and multiple comparisons limit interpretation.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.prelock_intervals outputs/prelock_archive/new-run
~~~
