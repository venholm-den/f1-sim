# Choosing the pre-lock model by weekend

There is no historical case here for deploying the selector. Circuit-specific results changed four later Fantasy decisions relative to using weekend format alone and reduced both average draft and free-transfer points. For race loss the selector simply matched the combined model in every later timed event.

## Walk-forward rule

- Compare the same archived control and combined forecasts from the [race replay](combined-prelock.md) and [Fantasy replay](combined-fantasy.md). The inputs are already averaged over simulations and seeds within each weekend. Each Fantasy policy uses its own synthetic decision history. Lower loss is better for the race, higher actual net points are better for Fantasy.
- Order by season and round. Before observing the weekend, average the combined gain over earlier weekends of the same format. Require three earlier same-format results before switching from control. The format-only selector switches for positive average gain.
- The adaptive selector starts with three copies of that format average, then adds one vote per earlier visit to this circuit across both formats. A same-format return contributes to both components. Select combined only when the blended mean is positive. Circuit IDs use the project's year-specific mappings, so Barcelona and Madrid stay distinct. Three is a heuristic, not a fitted optimum.
- Update only after scoring each weekend. Stage-only rows never inform timed rows and vice versa. The first year (2024) supplies initial history. Evaluate all 2025–26 weeks sequentially, updating between rounds. These historical outcomes were inspected in earlier studies, so this chronological split is not an untouched validation sample. The timed group uses a proxy deadline and assumes earlier outcomes are available by the next event.

## Timed evaluation, 2025–26

Gains are mean improvements over each comparator. A positive race gain means reduced loss. Fantasy gains are net points per weekend. Keep is the unchanged held roster and boost.

| Objective | Format | Combined choices | Gain vs control | Gain vs combined | Gain vs Keep |
|---|---|---:|---:|---:|---:|
| Race | Standard | 20/20 | +0.0955 | 0 | — |
| Race | Sprint | 6/6 | +0.1342 | 0 | — |
| Draft | Standard | 18/20 | +11.03 | −1.90 | — |
| Draft | Sprint | 0/6 | 0 | +15.33 | — |
| Free only | Standard | 18/20 | +9.40 | −0.37 | +1.38 |
| Free only | Sprint | 0/6 | 0 | −24.06 | −41.89 |
| Paid allowed | Standard | 20/20 | +8.27 | 0 | +1.07 |
| Paid allowed | Sprint | 0/6 | 0 | −22.28 | −43.94 |

The venue override switched drafts to control in the United States and São Paulo in 2026, and free-only transfers in Singapore 2025 and São Paulo 2026. Relative to format alone this lost 1.90 points per standard draft and 0.37 per standard free-only decision. The race result also varied by year. In 2026 the selector increased loss by 0.0506 on four timed standard weekends and 0.0339 on one Sprint.

Paid-allowed standard gains versus Keep have a descriptive 95% interval of −23.15 to +23.73. Sprint paid-allowed gains versus Keep range from −86.61 to +5.33 by the same calculation. The evaluation resamples weekend differences 10,000 times with seed 20261217. These intervals condition on observed selections, ignore temporal dependence and do not adjust for multiple comparisons. Keep the Sprint hold default. Future comparisons should include a fixed combined arm to test the incremental value of selection.

## Reproduction

From the primary checkout with the original per-weekend files, choose a new destination.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.adaptive_models outputs/adaptive_models/new-study
~~~

[Decisions and evidence counts](../outputs/adaptive_models/r1/choices.csv) · [Evaluation and intervals](../outputs/adaptive_models/r1/evaluation.csv) · [Annual results](../outputs/adaptive_models/r1/annual.csv) · [Input hashes](../outputs/adaptive_models/r1/protocol.json)

## What happens when rosters carry over?

Use the earlier paid-allowed selections at each timed lock. The simulator supplies the current round, then a three-round planner uses historical form, price estimates and one Triple Boost per season. Each policy carries its own lineup, bank and transfer allowance. The selector learns from paired one-week decisions. It never uses the rolling policies' realised scores to choose the current arm.

| Season | Fixed control | Fixed combined | Format only | Format and circuit |
|---|---:|---:|---:|---:|
| 2024 | 3,789 | 3,532 | 3,624 | 3,624 |
| 2025 | 3,805 | 3,643 | 3,866 | 3,866 |
| 2026 | 3,996 | 4,083 | 4,091 | 4,091 |
| 2025–26 | 7,801 | 7,726 | 7,957 | 7,957 |

Across the 62 rounds starting at round four, the adaptive path used the combined model 32 times and control 12 times. All policies used the same form fallback 18 times. Earlier team differences still affect those rounds. Adding circuit history produced no extra benefit over format for this transfer policy.

The [main paths](../outputs/adaptive_rolling/r3/report.json) restart all policies together on a missing held asset, with eight starts including three opening drafts. Removing one-week strategies from the prior joint comparison shifted the 2026 restart from round 15 to round 20. Only compare totals inside a given experiment. Across all three years format selection trailed control by nine points. In a [sensitivity check](../outputs/adaptive_rolling/r2/annual.csv) restarting on any market exit, fifteen starts gave format selection a 111-point lead. The finding is sensitive to roster handling. Preserve the fixed defaults.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.adaptive_rolling outputs/adaptive_rolling/new-run
.\.venv\Scripts\python.exe -m scripts.adaptive_rolling outputs/adaptive_rolling/exit-check --reset-on-exit
~~~

The script reads the verified joint forecast archive and outputs/adaptive_models/r1/choices.csv. [Season totals](../outputs/adaptive_rolling/r3/annual.csv) · [All weekends](../outputs/adaptive_rolling/r3/weekends.csv)
