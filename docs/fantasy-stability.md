# Fantasy optimiser stability

The diagnostic re-optimises against the equal-weight mean of every seed's asset projections. All seeds use the same market, prices, budget, held team, boost rules, transfer allowance, locks and exclusions. The pooled choice may differ from a majority vote. Every choice uses the existing legal-team optimiser and signed transfer fees.

Agreement counts compare each optimum with the pooled choice, both for roster and boost. A disagreement in either triggers review. For a held team, the minimum and maximum gains score the same pooled choice against the unchanged held roster and boost on each projection. Any nonpositive gain for a changed decision also triggers review. This does not submit or promote a team. Stable picks may still be wrong.

The separate split-batch check verifies frozen draw file hashes, asset identities, dimensions and mean projections before using disjoint groups of simulation columns. The full forecast determines the pooled choice, even when the batch sizes differ. This sensitivity check cannot establish agreement across independently seeded reruns. A missing or invalid archive produces no diagnostic.

## Reproduction

From the main checkout with the December 2026 inspected archive, specify a new output directory.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.seed_stability --workspace "$env:LOCALAPPDATA\RaceWorkbench" --output outputs/seed_stability/new-study
~~~

The study reruns fixed and retirement arms across eight FP2 and FP3 checkpoints at 5,000 draws each for seeds 42, 123 and 777. All 48 historical lineup choices, boosts and realised scores matched the previous phase. Outcomes enter only for retrospective scoring. [Summary](../outputs/seed_stability/20261216/summary.csv) and [seed choices](../outputs/seed_stability/20261216/report.json).

All six fresh draft checkpoints agreed for the fixed control. Three disagreed for the retirement model.

| Retirement checkpoint | Decisions agreeing with pool | Realised seed range | Pooled net |
|---|---:|---:|---:|
| São Paulo FP2 | 2/3 | 138–192 | 192 |
| São Paulo FP3 | 2/3 | 170–186 | 170 |
| Qatar FP2 | 2/3 | 133–155 | 133 |

These are six checkpoints on four weekends. Neither seeds nor repeated stages are independent races. Both Abu Dhabi held-team checkpoints used stale prices and are reported separately. No fresh held-team performance claim is supported. The pooled choice does not reliably beat individual seeds. The practical benefit is identifying fragile moves and separating boost disagreement from asset turnover.

## Workbench behaviour

Source forecasts that save Fantasy draws and run at least 5,000 simulations also run three independent checks. Seeds advance from the primary seed by one, two and three modulo 2³². Each check runs 10% of the primary count rounded down, capped at 5,000. A 100,000-draw forecast therefore adds 15,000 simulations. The shorter runs can give noisier choices than the main run.

The checks use the same grid, weather, Sprint settings, scoring and pit-stop estimates. The forecast saves asset means in fantasy_seed_checks.json. The decision records the checksum for replay. Invalid evidence triggers review. Older archives without seed evidence can use five disjoint batches where available.

Workbench also flags a pooled lineup or boost that differs from the primary optimum. The check is advisory. Sprint Keep stays the default for a held team. No scheduled runtime or desktop build was replaced.
