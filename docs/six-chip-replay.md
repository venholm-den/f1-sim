# Six-chip season replay

The unrestricted inventory gained **25 points over no chips** across 71 reconstructed 2024–26 rounds. It trailed Triple Boost alone by 103. Each path began with a $100m draft and carried bank, holdings, chip usage and transfer allowance through the season. The six-chip path used every chip once each year.

| Available inventory | 2024 | 2025 | 2026 | Total |
|---|---:|---:|---:|---:|
| None | 4,421 | 4,757 | 5,141 | 14,319 |
| Triple Boost | 4,546 | 4,782 | 5,119 | 14,447 |
| All six | 4,748 | 4,659 | 4,937 | 14,344 |
| All except Triple Boost | 4,547 | 5,173 | 4,894 | 14,614 |

The last policy led among the nine initial inventory comparisons. Its advantage came from 2025 and reversed in both other years. There is no reliable basis here for removing Triple Boost or changing the live strategy.

## Saving chips for Sprints

The opening results prompted three exploratory timing tests. Start with all six chips and withhold the named options on standard weekends until the last three rounds. On Sprints or during the last three rounds the same reserve rule may choose them. A deferred chip stays available for future decisions.

| Deferred chip | 2024 | 2025 | 2026 | Total | Difference from unrestricted |
|---|---:|---:|---:|---:|---:|
| Limitless | 4,809 | 4,659 | 4,937 | 14,405 | +61 |
| Triple Boost | 4,594 | 5,238 | 4,928 | 14,760 | +416 |
| Both | 4,683 | 5,238 | 4,928 | 14,849 | +505 |

Reserving both scored 530 more than no chips and 402 more than Triple Boost only. Against unrestricted use it lost 65 in 2024, gained 579 in 2025 and lost 9 in 2026. This changes subsequent lineups and other chip timing. The entire advantage depends on one season, so keep this as a candidate for future testing.

## What chips contributed

The first measure compares the chosen action with that weekend's no-chip optimiser on the same entering team. This includes differences in roster and boosts. The second compares the full season path with an independently replanned path excluding that chip. Positive values favour availability.

| Chip | Direct points across three seasons | Full minus path without chip |
|---|---:|---:|
| Limitless | +393 | +333 |
| Wildcard | +83 | +332 |
| No Negative | +107 | +214 |
| Triple Boost | +84 | −270 |
| Final Fix | +34 | +34 |
| Autopilot | +7 | +7 |

Direct differences total +708. Later holdings, transfers and chip timing explain how this becomes only +25 versus the independent no-chip path. The second column of effects is non-additive. Limitless was spent at round two every year. The reserve heuristic tends to use valuable chips early, which deserves prospective testing.

## Protocol and limits

- Use [local chip rules](fantasy-chip-strategy.md) throughout, including 2× plus a separate 3× driver, two free transfers with one carried and ten points per paid transfer. This is a common rule scenario applied to historical scores. Neither season-specific eligibility changes nor personal account state are certified. Each of six exclusion paths starts with one chip marked unavailable.
- Reconstruct Fantasy Tools prices, entrants and outcomes. The prior-season library begins in 2023. Forecast from current price and previous form, previous-year event and Sprint scores using the rolling planner's form estimator. Current session results are excluded before lock. This tests chip inventory separately from the joint simulator study. Archived quotes and active flags may have been corrected after lock.
- Autopilot uses 12 aligned earlier weekend scores recentered to forecast means, imputing a zero residual for absent drivers. Disable when history is missing. Estimate No Negative protection from the preceding 12 weekends with one zero prior. Settle against source nnPoints reconciled across available qualifying, Sprint and race totals.
- Revalue absent holdings at their last observed price with a prohibitive projected score to charge replacements. Disable No Negative when an absent driver could survive its floor. Limitless restores prior holdings. Across 852 decisions, 73 contained absent starting assets and none scored an absent driver. All 36 season paths reconciled between rounds with nonnegative cash and seven held assets.
- Final Fix uses a proxy check one hour before scheduled GP start, assuming qualifying ends two hours after scheduled start and any Sprint finishes within one hour. Require those proxy end times to precede the check and qualifying points for every active driver. Use equal weights on earlier GP form with a 75%-of-price prior and twice qualifying points plus three. Settle only GP points for the swap. These are inspected assumptions. Archived publication times, historical delays and genuine post-Q availability remain unverified. No post-Q information enters the pre-lock decision.

[Season comparisons](../outputs/six_chip/r2/summary.csv) · [Unrestricted chip actions](../outputs/six_chip/r2/chips.csv) · [Full paths and hashes](../outputs/six_chip/r2/replay.json)

~~~powershell
.\.venv\Scripts\python.exe -m scripts.six_chip_replay outputs/six_chip/new-run
.\.venv\Scripts\python.exe -m pytest -q tests/test_six_chip_replay.py
~~~
