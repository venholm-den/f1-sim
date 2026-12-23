# Planning chip timing over the full calendar

Across the 71 reconstructed rounds, calendar planning gained 518 points over no chips but finished 12 behind the simpler Sprint reserve. Its differences from the Sprint policy were +23, −466 and +431. This is too variable to promote. Use the Sprint reserve as a reference in future prospective tests.

| Policy | 2024 | 2025 | 2026 | Total |
|---|---:|---:|---:|---:|
| No chips | 4,421 | 4,757 | 5,141 | 14,319 |
| Triple only | 4,546 | 4,782 | 5,119 | 14,447 |
| Six chips, fixed reserves | 4,748 | 4,659 | 4,937 | 14,344 |
| Save Triple and Limitless for Sprints | 4,683 | 5,238 | 4,928 | 14,849 |
| Replan to season end | 4,706 | 4,772 | 5,359 | 14,837 |

All 284 baseline actions, starting and ending states, scores and swaps matched the [previous season replay](six-chip-replay.md). The new path used each chip once in every year. Season paths are linked and have already been inspected. There is no untouched test season.

## How the planner works

1. Use the same pre-lock projections and chip rules as the previous replay. At each round forecast every later circuit from its scheduled name and Sprint flag, current prices, previous results and past circuit form. No future quotes, later entrants or target outcomes enter those gains. Reconstructed market corrections and publication times are still uncertain.
2. Optimise eligible chips against the no-chip alternative for each round. Later opportunities use the current no-chip optimum as a common reference team with its resulting cash and next free allowance. Hold that anchor and today's prices fixed across future scenarios. This approximates future gains without claiming to optimise all possible roster and price paths.
3. Dynamic programming compares saving with spending each available chip. The continuation value uses the next round and remaining inventory. Chips cannot repeat or share a round. Equal-value ties favour waiting. The optimum is exact for the supplied gain table. Each real opening choice changes the team and cash used in the next replan.
4. Final Fix gets a conditional 12-point opportunity estimate from the season policy. A scheduled Fix means leave the pre-lock slot open. Only after qualifying, on a no-chip weekend where eligible, compare the best positive legal swap against the future value lost by removing Final Fix from inventory. The post-Q check follows the previous proxy clocks and GP-only settlement. No swap occurs solely because the planner allocated a slot.
5. Execute only this round, carry the settled team, and repeat. This is a retrospective experiment, separate from the desktop planner, account and scheduler.

## Usage

`src.fantasy_chip_calendar.schedule(opportunities, used=())` takes chronological dictionaries of available chip gains. `plan_calendar(report, future)` takes the current six-chip report and one such dictionary for every later round. The returned recommended field excludes a provisional Final Fix. A non-null post_q_hurdle gives the minimum to beat in a separate eligible post-Q assessment.

From the main checkout with the original six-chip reference and local captures, use a new destination.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.dynamic_chips outputs/dynamic_chips/new-run
.\.venv\Scripts\python.exe -m pytest -q tests/test_dynamic_chips.py
~~~

[Season totals](../outputs/dynamic_chips/r1/summary.csv) · [Chip actions](../outputs/dynamic_chips/r1/chips.csv) · [Plans, projected gains and hashes](../outputs/dynamic_chips/r1/replay.json)
