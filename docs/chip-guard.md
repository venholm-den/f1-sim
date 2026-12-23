# Dynamic chip planner with guarded ordinary transfers

The agreement policy scored 5,361 in 2026, **two points above 5,359**. It led dynamic planning in each of the three inspected years, but its three-year total trails the [opening consensus](unified-hybrid.md) benchmark of 15,362. The two-point edge is too small to regard as a dependable improvement.

| Policy | 2024 | 2025 | 2026 | Total |
|---|---:|---:|---:|---:|
| Dynamic control | 4,706 | 4,772 | 5,359 | 14,837 |
| Form transfers, hybrid boost | 4,706 | 4,772 | 5,359 | 14,837 |
| Hybrid transfers, form boost | 4,730 | 4,973 | 5,268 | 14,971 |
| Agreement | 4,777 | 4,972 | 5,361 | 15,110 |
| Agreement plus ten-point buffer | 4,796 | 4,861 | 5,313 | 14,970 |

## Decision rules

The four alternatives were fixed before this run on previously inspected seasons. Each reuses the [dynamic calendar](dynamic-chips.md), including its form-based chip lineups, synthetic opening team and conditional post-qualifying Final Fix. The archive supplies an equal blend of Direct and form for each asset on timed weekends only. The replay verifies the equal split and matches current quotes. If the calendar recommends a pre-lock chip, a current holding is inactive, there is no prior team or the timed forecast is missing, execute the dynamic policy on that team's state.

On other weekends, the two boost variants independently change one component of the transfer decision. Agreement instead compares the hybrid-optimal team against holding the current assets with a refreshed hybrid boost. Both Direct and form must project a gain after fees over that same hold lineup. The buffered alternative requires both gains to exceed ten points, equal to one transfer penalty. All policies carry holdings, cash, chips and free transfers forward. No target weekend outcome is supplied to pre-lock planning. Final Fix uses the same qualifying-time proxy as the control. Market revisions and availability assumptions remain retrospective.

## Why two points

All paths matched through Bahrain. Agreement then lost 39 in Singapore and 47 in the United States, recovered 41 in Mexico City and five in São Paulo, lost 12 in Las Vegas and recovered 30 in Qatar. This left it **22 behind** across the six timed rounds. The final 24-point gain came from the resulting different holdings on the Abu Dhabi fallback weekend. Neither model had a timed forecast there. A season total cannot establish better direct forecasting accuracy.

The exact dynamic control matched all 71 archived decisions, including lineups, calendar, swaps, scores and both team states. All 355 records across 15 season paths passed continuity, budget, seven-holding and terminal-state checks. These results are historical research only.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.chip_guard outputs/chip_guard/new-run
.\.venv\Scripts\python.exe -m pytest -q tests/test_chip_guard.py tests/test_dynamic_chips.py
~~~

[Year totals](../outputs/chip_guard/r1/annual.csv) · [Weekend scores](../outputs/chip_guard/r1/events.csv) · [Decisions](../outputs/chip_guard/r1/replay.json)
