# Championship replay

Use r3. Earlier runs explored different fallbacks and used a rolling reference for some chip adjustments. The corrected comparison always measures chip gains against the same one-week optimum.

## Method

- Reproduce the [opening consensus](unified-hybrid.md) control for each race, checking every event score against the pinned benchmark. Carry seven assets, bank, boost, transfers and chip inventory through each season.
- Resources compares holding the team and three rolling proposals from Direct, historical form and the equal mix. Rank each by the lower of the two opening gains after fees, plus two points per projected million of portfolio value and three points per saved transfer. Price the retained holdings at projected next-lock quotes and add bank. Constants common across moves cancel. These values are assumptions, excluded from realised scores.
- Championship also applies that resource differential to immediate chip gains before scheduling the six chips over the remaining season. Value Limitless using the restored squad. Future chip estimates retain the original common portfolio. Final Fix remains conditional on a later qualifying check. This is a short-horizon approximation.
- Restrict changes to timed forecasts. Use the original policy for the 24 untimed weekends, forced exits and season finales. Forecasts use earlier results, current prices and scheduled event names and formats. Settlement sees outcomes only after selection. Market and roster history remain retrospective.
- Wealth includes unspent bank plus retained holdings at that lock's quoted prices. Closing wealth is measured at final-lock prices. Carry counts decisions yielding three free transfers, including any terminal carry. Fees are signed point deductions.

## Reproduction

Run from the main checkout with a fresh destination.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.championship outputs/championship/new-study
.\.venv\Scripts\python.exe -m pytest -q tests/test_championship.py tests/test_unified_hybrid.py
~~~

[Paired races](../outputs/championship/r3/events.csv) · [Wealth and fees](../outputs/championship/r3/value.csv) · [Decisions and hashes](../outputs/championship/r3/replay.json)

## Results

| Policy | 2024 | 2025 | 2026 | Total |
|---|---:|---:|---:|---:|
| Opening consensus | 4978 | 5206 | 5178 | 15362 |
| Resources | 4695 | 4935 | 5178 | 14808 |
| Championship | 4695 | 4960 | 5178 | 14833 |

Retain opening consensus. The resource adjustment lost 554 points. Revising chip timing recovered 25, leaving a 529-point shortfall. Championship played 18 chips against 17 for control and both paid 30 points in fees. Closing wealth fell by 3.4m in 2024 and 1.1m in 2025, with identical 2026 closing wealth. The simple resource weights failed to improve realised team value. All 213 decisions across nine season paths passed continuity and terminal-state checks.
