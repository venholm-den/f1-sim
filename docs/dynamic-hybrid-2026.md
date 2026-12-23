# Dynamic chips and hybrid transfers in 2026

**5,418 points (+59, 1.10%)** from one continuous, reconstructed season. The leading strategy gained 35 points over the six weekends with timed forecasts and 24 more at the finale through the squad carried into a form-only decision. The same strategy lost 23 in 2024 and gained 417 in 2025. No live changes were made.

## Where the margin came from

| Weekend | Dynamic | Adaptive opening | Swing | Running lead |
|---|---:|---:|---:|---:|
| R1–16 combined | 3,534 | 3,534 | 0 | 0 |
| Singapore | 284 | 245 | −39 | −39 |
| United States | 223 | 218 | −5 | −44 |
| Mexico City | 232 | 246 | +14 | −30 |
| São Paulo | 331 | 302 | −29 | −59 |
| Las Vegas | 266 | 328 | +62 | +3 |
| Qatar | 188 | 220 | +32 | +35 |
| Abu Dhabi | 301 | 325 | +24 | +59 |

Both played Wildcard in China, Limitless in Miami, Triple Boost in Canada, Final Fix in Hungary and Autopilot in the Netherlands. The challenger deferred No Negative from São Paulo to Las Vegas. Those two races together gained 33. Different rosters and boosts also affect the comparison. Excluding the Las Vegas swing alone would erase the season margin.

## All strategies tested

| Policy | 2024 | 2025 | 2026 | Total | 2026 vs dynamic |
|---|---:|---:|---:|---:|---:|
| adaptive_opening_3 | 4683 | 5189 | 5418 | 15290 | 59 |
| adaptive_consensus_3 | 4482 | 5371 | 5362 | 15215 | 3 |
| fixed_consensus_2 | 4697 | 5576 | 5362 | 15635 | 3 |
| fixed_consensus_3 | 4725 | 5006 | 5362 | 15093 | 3 |
| agree | 4777 | 4972 | 5361 | 15110 | 2 |
| dynamic | 4706 | 4772 | 5359 | 14837 | 0 |
| hybrid_boost | 4706 | 4772 | 5359 | 14837 | 0 |
| adaptive_equal_3 | 4591 | 5078 | 5322 | 14991 | -37 |
| fixed_equal_3 | 4636 | 5074 | 5322 | 15032 | -37 |
| fixed_equal_2 | 4694 | 5209 | 5322 | 15225 | -37 |
| buffer | 4796 | 4861 | 5313 | 14970 | -46 |
| adaptive_equal_1 | 4777 | 5274 | 5310 | 15361 | -49 |
| fixed_opening_3 | 4684 | 5169 | 5293 | 15146 | -66 |
| fixed_opening_2 | 4646 | 5169 | 5293 | 15108 | -66 |
| form_boost | 4730 | 4973 | 5268 | 14971 | -91 |
| fixed_equal_1 | 4821 | 5177 | 5232 | 15230 | -127 |

The suffix gives the transfer horizon in weekends. The chip calendar always replans through season end. Fixed uses a 50/50 blend of Direct and historical form. Adaptive estimates separate blend weights from earlier weekends with shrinkage toward 50/50. The internal label "equal" means using that family's blended proposal directly.

For ordinary transfers, opening considers three candidate rosters from Direct, form and their blend alongside holding. It chooses the highest worst-case improvement over holding according to Direct and form for **this weekend**. Consensus includes projected future gains too. The winning policy generates three-week proposals but scores only their opening moves. Chip rounds and forced exits use the blended optimizer. See [guarded transfers](chip-guard.md) for the four other variants.

## What to test next

Freeze adaptive opening and fixed two-week consensus as challengers against dynamic form. Two-week consensus led across three years (+798), driven by 2025 (+804). Neither has an untouched test season. Record decisions before each Fantasy lock and log conditional Final Fix separately. Report timed and fallback results separately.

The control and 15 challengers each carried team, bank, free transfers and chips across 71 rounds. Only R17–22 of 2026 had timed forecasts. The other 17 rounds used form. The [independent audit](audit-fantasy-2026.md) rescored all 368 decisions for 2026 from archived asset totals under project rules. Historical prices, active flags and forecast timestamps are subject to the limitations in that audit. The 2026 winner was selected after inspecting results.

## Reproduce locally

Run from the repository root with the archived inputs and existing guard and primary replays. Use fresh output directories.

```powershell
.\.venv\Scripts\python.exe -m scripts.dynamic_sensitivity outputs/dynamic_sensitivity/check
.\.venv\Scripts\python.exe -m scripts.dynamic_comparison outputs/dynamic_sensitivity/check outputs/chip_guard/r1 outputs/hybrid_dynamic/r2 outputs/dynamic_comparison/check
```

[Annual scores](../outputs/dynamic_comparison/r1/comparison.csv) · [Audited 2026 rosters and balances](../outputs/dynamic_comparison/r1/lineups.csv) · [Original fixed blend experiment](hybrid-dynamic.md)
