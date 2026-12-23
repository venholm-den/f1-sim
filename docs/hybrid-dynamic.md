# Dynamic chip planning with hybrid Fantasy projections

Full-horizon consensus finished 2026 with **5,362 points**, three more than the 5,359-point form control. This is an exploratory result on a season already inspected. The advantage is too small and too dependent on the last weekend to justify changing a live strategy.

## How the lead changed

| Race | Dynamic form | Three-week consensus | Difference | Running difference |
|---|---:|---:|---:|---:|
| Rounds 1–16 | 3,534 | 3,534 | 0 | 0 |
| Singapore | 284 | 245 | −39 | −39 |
| United States | 223 | 176 | −47 | −86 |
| Mexico City | 232 | 228 | −4 | −90 |
| São Paulo | 331 | 325 | −6 | −96 |
| Las Vegas | 266 | 333 | +67 | −29 |
| Qatar | 188 | 195 | +7 | −22 |
| Abu Dhabi | 301 | 326 | +25 | +3 |

Only rounds 17–22 had timed forecasts. The challenger moved No Negative from São Paulo to Las Vegas. Both its team and chip use differed from control, so the Las Vegas gain cannot be attributed to the chip alone. The six timed rounds lost 22 points. Both policies used form at Abu Dhabi but carried different holdings into that weekend. The 25-point swing in the finale accounts for the entire positive margin.

## Construction

Each policy starts at 100m and carries its own budget, holdings, transfer allowance and spent chips. Planning uses the original [dynamic chip calendar](dynamic-chips.md), including the no-chip optimum of each particular team as the anchor for future chip values. No future quote enters that calendar. All policies retain the same original form-only decision method on origins without a timed forecast. Stocks of available chips and funds may still differ.

For timed openings, blend Direct and form equally using the [verified hybrid archive](hybrid-fantasy.md). Recenter historical deviations for Autopilot and add prior category protection for No Negative. Drafts, compulsory sales and chip plays use the immediate optimiser. On ordinary rounds, equal_1 retains its one-week optimum. Equal_3 uses a three-week proposal. Both consensus policies compare proposals from each model and their equal blend with holding the current team and boost. Opening_3 maximises the lower estimated opening gain across the two models. Consensus_3 additionally counts the proposal's future estimated points advantage, using common later form and projected prices. Only the first step is executed. Review Final Fix separately after qualifying.

Pre-lock calculations receive asset identity and price, prior outcomes, schedule and available forecast means. The control must reproduce every original decision record including state, swaps and scores. Historic markets and active flags are reconstructed. Timed origin eligibility and simulated post-qualifying windows cannot prove the same decisions would have been available live.

## Reproduction

From the main checkout use fresh destinations. The first command runs 2026 only.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.hybrid_dynamic outputs/hybrid_dynamic/new-2026
.\.venv\Scripts\python.exe -m scripts.hybrid_dynamic outputs/hybrid_dynamic/new-all --all-years
.\.venv\Scripts\python.exe -m pytest -q tests/test_hybrid_dynamic.py tests/test_dynamic_chips.py tests/test_unified_hybrid.py
~~~

## All seasons

| Policy | 2024 | 2025 | 2026 | Total |
|---|---:|---:|---:|---:|
| Dynamic form | 4,706 | 4,772 | 5,359 | 14,837 |
| Equal 1 | 4,821 | 5,177 | 5,232 | 15,230 |
| Equal 3 | 4,636 | 5,074 | 5,322 | 15,032 |
| Opening consensus | 4,684 | 5,169 | 5,293 | 15,146 |
| Full-horizon consensus | 4,725 | 5,006 | 5,362 | 15,093 |

The full-horizon consensus gained 19, 234 and 3 points respectively against dynamic form. Equal 1 led this comparison over three years. The separate [unified replay](unified-hybrid.md) with its different reserve policy remains stronger over the three years at 15,362.

All 355 decisions passed continuity checks across 15 complete season paths. The 2026-only rerun and the full comparison agree on every 2026 decision. Both dynamic form and full-horizon consensus incurred 10 points of fees in 2026.

[Annual scores](../outputs/hybrid_dynamic/r2/annual.csv) · [Weekend points](../outputs/hybrid_dynamic/r2/events.csv) · [Decision records](../outputs/hybrid_dynamic/r2/replay.json)
