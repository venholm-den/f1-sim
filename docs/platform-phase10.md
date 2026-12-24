# Phase 10 • Race accuracy, pre-lock trials and season comparisons

## Decision

Prioritise a paired retirement forecast trial against the existing simulator on identical pre-lock inputs. The historical gain is consistent across three seasons. The other three differences are small relative to their uncertainty. Keep current defaults and the chip calendar unchanged. Session Forecast stays disabled.

## Historical screen

The [full breakdown](../outputs/phase10/accuracy.md) covers 2024–26. Five 2023 weekends initialise rolling form. Each prediction is generated before adding the outcome. Each weekend has equal weight. Lower scores are better. The [paired results](../outputs/phase10/paired.csv) use a two-lag Bartlett standard error of the mean difference, with no pairing across season boundaries or compression of missing rounds. These are descriptive estimates.

| Target | Five-weekend form | Candidate | Difference ± one standard error | Weekends improved |
|---|---:|---:|---:|---:|
| Qualifying MAE, places | 2.939 | 2.895 | −0.044 ± 0.039 | 43/71 |
| Classified finish MAE, places | 2.864 | 2.826 | −0.038 ± 0.038 | 37/71 |
| Retirement Brier score | 0.1314 | 0.1128 | −0.0186 ± 0.0025 | 60/69 |
| Constructor Fantasy MAE, points | 17.168 | 17.076 | −0.092 ± 0.196 | 34/71 |

The retirement estimate pools driver and team observations with the recent field rate. Driver results can enter both groups. Mexico and Abu Dhabi 2026 lack matched race results. Position errors cover positive numeric classifications only. Constructor error worsened in 2024 and 2025. The historical market is reconstructed. No gain over the deployed simulator has been established.

## Workbench

Open Menu → Research → Fantasy research → Explore seasons. Inspect six strategies with three price assumptions in each season and an optional common roster in 2026. Each weekend includes net points, chips, boosts and team. Scenario ranges describe the selected strategy under different assumptions. They do not estimate future confidence intervals.

The Phase 9 recent-error replay scored 6,101 points across all three price assumptions in 2026 and 6,141 with the common roster. Only six of 23 weekends have timed forecasts. The accuracy experiment did not generate these totals. The comparison leaves the active team untouched.

## Prospective evidence

Follow the [projection and capture procedure](phase10-capture.md) before lock and the [independent tracking procedure](phase10-track.md) after results. Keep snapshots and result captures in the configured PC workspace. The app rereads the referenced pairs and rejects an invalid cohort as a whole. No 2027 results are available. Two synthetic weekends produced [99 scored observations](../outputs/phase10/tracking/verified/summary.csv) including sprint subsets. Do not sum sprint and weekend totals. Confirm 2027 rules, session labels and deadlines before use.

## Reproduction

From the main checkout with the original Phase 9 ledger, pinned market archives and local RaceWorkbench historical library available, these commands regenerate derived research outputs and the bundled comparison.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.p10_accuracy
.\.venv\Scripts\python.exe -m scripts.p10_report
.\.venv\Scripts\python.exe -m pytest -q (Get-ChildItem tests/test_p10*.py).FullName
~~~

Codex split the historical evaluation, capture and scoring work across three workers on 0a5bd9c plus the local Phase 9 changes. Claude suggested the season-aware variance calculation. Three local models provided 12 [review responses](../outputs/phase10/reviews.csv) with one additional stale job discarded. The code and tests determine acceptance.

The [packaged browser check](../outputs/phase10/acceptance.log) exercised the Windows executable in an isolated workspace at 390 and 1440 pixels. All 72 combinations per width reconciled to weekend totals and showed four accuracy rows. The ZIP passed CRC and bundled asset checks. Native WebView2 and a real 2027 result feed remain untested in this phase.
