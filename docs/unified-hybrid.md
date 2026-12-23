# Unified hybrid Fantasy optimiser

Three season paths per policy from 2024–26, including fees, carry, the 100m opening budget, changing prices, and all six one-use chips. Each policy executes only the opening move and replans at the next lock. The archive has 47 timed forecasts, 13 stage-only records and 11 missing origins. All policies fall back to form at the latter 24 weekends. Previous decisions still affect those scores.

| Three-week policy | 2024 | 2025 | 2026 | Total |
|---|---:|---:|---:|---:|
| Opening consensus | 4978 | 5206 | 5178 | 15362 |
| Full-horizon consensus | 4978 | 5052 | 5152 | 15182 |
| Equal mix | 4682 | 5275 | 5168 | 15125 |
| Form | 4736 | 4954 | 5097 | 14787 |
| Direct | 4830 | 4731 | 5132 | 14693 |
| Simulation control | 4673 | 4284 | 4843 | 13800 |

## Interpretation

Opening consensus gained 237 points over the [equal mix](hybrid-fantasy.md), with +152 across timed origins and +85 across missing origins. The 2024 gain of 296 exceeded the overall advantage. Full-horizon consensus gained 57 overall but lost 28 across timed origins. Both are retrospective, with substantial season and chip path dependence. Keep opening consensus as a candidate for fresh paired lock tests. Preserve existing defaults.

## Decision logic

The equal mix uses half Direct and half form. For each policy the [six-chip replay](unified-replay.md) schedules chips using its current team and the equal mix. Initial drafts, forced exits and pre-lock chip plays retain the equal optimiser. The same conditional post-qualifying Final Fix check runs on the chosen roster. Limitless restores the prior roster and boost. A chip can expire unused.

On ordinary timed rounds, build three rolling plans using equal, Direct and form for the current round, with common future estimates from prior results and projected prices. Include Keep with the existing boost, replanning the remaining horizon after carrying the free transfer. Compare each fixed path with Keep under Direct and form and select the path with the largest minimum expected gain. Ties prefer Keep, then equal, Direct and form. The opening variant compares first moves including fees. The full-horizon variant adds the difference in later projected scores including fees. Both variants still generate moves from up to three rounds. The calendar is decided before the consensus step. Future calculations approximate chip availability through the existing reserve policy.

Each consensus policy compared 36 ordinary timed openings. Opening consensus selected Keep 11 times, equal 17 and Direct 8. Full-horizon consensus selected Keep 13 times, equal 16 and Direct 7. Form influenced the downside comparison even when its proposal did not win outright.

## Reproduction

Run in the main checkout with an unused destination and the pinned equal-r1 and unified_replay/r2 archives.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.unified_hybrid outputs/unified_hybrid/r1
.\.venv\Scripts\python.exe -m pytest -q tests/test_unified_hybrid.py tests/test_unified_replay.py
~~~

The equal benchmark reproduced every archived score. Form and Direct matched across the two benchmark archives. The 213 new decisions passed checks for state continuity, valid holdings, nonnegative cash, no repeated chips and zero remaining rounds at season end. Inspect [events](../outputs/unified_hybrid/r1/events.csv), [annual scores](../outputs/unified_hybrid/r1/annual.csv) and [decisions and hashes](../outputs/unified_hybrid/r1/replay.json).
