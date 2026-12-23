# Unified Fantasy season replay

Run from the main checkout with a fresh output directory.

```powershell
.\.venv\Scripts\python.exe -m scripts.unified_replay outputs/direct_fantasy/r1 outputs/unified_replay/r2
.\.venv\Scripts\python.exe -m pytest -q tests/test_unified_replay.py tests/test_dynamic_chips.py tests/test_joint_replay.py
```

## Matched results

All totals include transfer fees, boosts, chip settlement and subsequent changes in holdings. The first four paths were run in r1. The r2 comparison adds the two form benchmarks after seeing the initial results and reproduces the original four totals.

| Projection | Horizon | 2024 | 2025 | 2026 | Total | Fees included |
|---|---:|---:|---:|---:|---:|---:|
| Simulation control | 1 | 4530 | 3957 | 4948 | 13435 | -180 |
| Simulation control | 3 | 4673 | 4284 | 4843 | 13800 | -140 |
| Direct Fantasy | 1 | 4919 | 4301 | 5089 | 14309 | -20 |
| Direct Fantasy | 3 | 4830 | 4731 | 5132 | 14693 | -50 |
| Historical form | 1 | 4736 | 4792 | 5025 | 14553 | -60 |
| Historical form | 3 | 4736 | 4954 | 5097 | 14787 | -70 |

Direct Fantasy with three-week planning gained 1,258 over the one-week simulation control. Of this, 874 came from changing projections alone, 365 from extending the control horizon alone and 19 from their interaction. The three-week historical form benchmark still finished 94 ahead. Direct beat it by 94 in 2024 and 35 in 2026, losing 223 in 2025. Keep all candidates offline. Three reused seasons cannot establish prospective uplift.

## Decision boundaries and assumptions

- All 18 paths begin with an empty team and the same 100m budget. The 426 decisions span 71 weekends. An audit confirmed each next start matched the prior end, with seven unique holdings, nonnegative cash, no reused chips and zero rounds remaining at the end of each season.
- The forecast file is checked against the direct experiment manifest and market captures against the manifest sources. Only the 47 timed origins use archived model means. The 13 stage-only and 11 absent origins fall back to historical form for every policy. Past decisions still affect later totals. These are retrospective reconstructions using the archived schedule, market and active flags.
- Before lock, inputs are restricted to market identities and prices, prior results, and calendar names and formats. The next two rounds use prior form and projected prices. The planner executes only its first step. Inactive holdings retain their last quote for outgoing transfer accounting. Initial drafts, forced exits and pre-lock chip plays use the single-week chip optimiser.
- The six-chip calendar compares current gains against future opportunities estimated from a common 100m form-based reference team at current prices. The reference team is used only to estimate reserves. Each actual team keeps its own holdings, bank, transfers and chip inventory. Chip timing is planned first, then ordinary transfers. This approximation does not optimise every future chip and roster jointly.
- Autopilot uses historical residuals shifted to current driver means when aligned draws exist. No Negative uses historical category protection for decisions and archived category totals for settlement. Final Fix is reviewed separately after qualifying using the existing time checks and remaining-race forecast. Limitless restores holdings.
- Inspect `events.csv` for paired weekend deltas, `annual.csv` for totals and `replay.json` for input hashes, states, conditional plans and executed decisions. No activation or deployment follows this experiment.

## Where the difference arose

Three-week Direct trailed three-week form by 228 points on the 47 timed weekends. It gained 134 on the 11 missing weekends and broke even across the 13 stage-only weekends. These are contributions from season paths. They include inherited teams, budgets and chip inventories. For example, both policies used the same fallback forecast in Miami 2025, where Direct spent Limitless and gained 101 points over form.

The two largest losses in 2025 were Las Vegas (−122, both boosted Verstappen without chips) and Belgium (−118, form played Triple Boost). Canada gained 139 with Piastri as the Direct boost and Norris as the form boost. A useful follow-up is to replay the same opening team and chip inventory at each timed lock to isolate decision quality from season carryover.
