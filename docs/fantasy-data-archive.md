# Weekly Fantasy prices and actual scores

The Fantasy page now has a source-labelled archive, season/Grand Prix/asset/source filters, current official market prices, and **Refresh selected season**, **Download all seasons**, and **Open CSV archive** controls. Existing simulation projections retain the project's scoring assumptions and remain separate from collected actual scores. Chips, personal team multipliers and transfer penalties are not included in the collected asset scores.

Public data sources:

- Official [F1 Fantasy statistics](https://fantasy.formula1.com/en/statistics): the public schedule and `feeds/drivers/{gameweek}_en.json` feeds used by its web app, containing drivers, constructors, quotes and gameweek/session/season points. Current and latest completed gameweeks are collected.
- [F1 Fantasy Tools statistics](https://f1fantasytools.com/statistics): its public `/api/statistics/{year}` endpoint used by the season selector. It exposes 2023 onward. 2021 and 2022 are unavailable through this source. No login, private export API or credentials are used.

The existing hourly `scripts.auto_forecast` command checks collection independently of forecast eligibility and post-race-only mode. Successful current-season collection is throttled to six hours; failed sources retry after one hour and do not prevent forecasts or replace their last successful data. Older completed seasons download once unless explicitly refreshed. `--check-only` performs no Fantasy collection. Discord delivery and existing frozen forecasts are unchanged.

Run a backfill:

```powershell
.\.venv\Scripts\python.exe -m scripts.refresh_fantasy_data --years 2023 2024 2025 2026
```

Add `--force` to recheck already downloaded seasons. The default workspace is the main project. `--workspace` allows an explicit archive workspace. The desktop reads the configured PC automation workspace when available, falling back to its local workspace, and polls the archive while Fantasy is open.

## Files and provenance

`data/fantasy_market/weekly_history.csv` is a convenient export of the latest source records. Each immutable `captures/<capture>/` directory contains `raw.json`, normalized `rows.csv`, and a manifest with UTC capture time, source URL and SHA-256 checksums. `index.json` atomically selects the latest successful captures. Source corrections create new captures; previous captures remain available. Corrupt normalized captures are rejected by readers. The local archive is ignored by Git.

Rows are identified by source, season, source round, asset type and source asset ID. Both sources remain visible independently, including disagreements and historical substitute drivers. Source Grand Prix names/countries/race dates are retained; a simulator venue override does not silently remap the Fantasy source calendar. A historical capture made today is not evidence that a price or result was known before that race.

Official incomplete gameweeks are marked **provisional**. Missing scores stay blank; genuine zero and negative scores are preserved. Empty future rounds do not generate zero-point actual results. Historical `price` and `priceChange` retain the source-reported meaning; no unsupported pre-race/post-race transformation is made.

## New forecast value calculations

New PC forecasts may use a captured official driver quote only when its season and event match, it was captured before simulation time, the race is still in the future and the capture is less than seven days old. The run writes `fantasy_market_prices.csv` with per-driver source URL and capture time, and automated forecasts freeze that file alongside their summary. The manual price template remains the fallback. Historical round prices and actual scores do not enter race probabilities, model training or retrospective value estimates. Existing frozen values remain unchanged.

## Scoring check and team picker

`python -m scripts.verify_fantasy_scoring` re-scores every archived tools capture with the simulator's Fantasy table and prints each session total that differs from the game's. Forecasts now also write `fantasy_constructor_summary.csv`.

The Fantasy view's team picker scores every legal team of five drivers and two constructors for the selected run at the latest active official quote, with the boost on the best driver. Assets can be locked in or left out. With your current team, bank and free transfers entered, it plans transfers: each change past the free ones costs 10 points, and it shows the gain over keeping your team. The team is entered by hand; the app does not sign in to the F1 Fantasy account.

## FP3 evaluation

In **Fantasy → Starting team**, choose T1 or T2 and save the held lineup, bank,
free transfers and current 2× driver. Each slot can be saved before forecasts
arrive. Inactive assets stay visible in the saved lineup and are flagged for
the transfer comparison. The pre-lock backtest uses T2 and earlier records
from before team slots were available. Use **Before team lock** to compare
keeping the current lineup, the best lineup within your free transfers and
the best lineup when paid transfers are allowed. The latest eligible practice
forecast selects the options, and each eligible forecast scores those same
lineups. The saved view shows official net points and breaks down the difference
from keeping the team into transfer impact, boost impact and penalties. The archived
decision section reads the latest held-team final-cutoff backtest available in
the configured forecast workspace.

The readiness check refreshes while the Fantasy view is visible. It shows the
deadline, rules, quote, eligible forecast and starting team. A standard weekend
can use confirmed FP2 if FP3 is late. A Sprint requires confirmed FP1 and Sprint
projections. A quote older than the six-hour collection interval is flagged and
withheld from unattended capture. You can still review and save it manually.

Check saved starting teams from the command line and add `--capture` to write
ready comparisons without opening the Workbench:

```powershell
.\.venv\Scripts\python.exe -m scripts.fantasy_prelock --workspace "$env:LOCALAPPDATA\RaceWorkbench" --market-workspace C:\code_project\f1-sim
```

Retries of the same forecast, quote, team and deadline reuse the original
capture. Any new capture must still be before the current lock. Reviews use
completed official scores captured after lock.

New forecast snapshots freeze the constructor and driver summaries together.
New saved decisions contain the priced driver and constructor projections for
each eligible stage, forecast hashes and available model settings, the market
quote and its capture time, the starting team and team rules, and the archived
deadline rechecked at save. The package checksum covers all saved inputs and
lineups. Replay it without the forecast or market workspace:

```powershell
.\.venv\Scripts\python.exe -m scripts.fantasy_prelock --replay path\to\comparison.json
```

Older saved decisions remain readable in Workbench. Older forecasts use their
constructor companion file, labelled as legacy in the decision package. Local
checksums and clocks support reproducibility and do not attest the time externally.

The separate Windows task **F1 Sim - FP3 Fantasy Shadow** checks for Qatar and
Abu Dhabi FP3 forecasts every ten minutes beginning at 15:35 and 11:35 UK
time respectively. It also checks for completed scores on the following Monday,
Wednesday and Friday. It uses the logged-in Windows account and archived local
inputs. The scheduled forecast task remains the producer of the FP3 input.

The shadow compares 10,000 simulations per arm with the same seed, frozen FP3
inputs and scoring code. It verifies that the original race projection can be
reproduced and checks for team lock again after simulation. The paired teams
use the same archived quotes, a \$100m budget and 2× boost. Use the saved app
decision to assess a held team and transfer costs. The review uses official
Fantasy totals, with race components from Fantasy Tools when its per-driver
race total agrees with the official total.

Read `outputs/fp3_fantasy_shadow/latest_review.json` for the score breakdown.
The timestamped forecast jobs identify the records in the `prospective` and
`retrospective` subdirectories. Two archived weekends reproduced exactly for
the retrospective comparison. Use fresh paired decisions before considering a
model change. After a protected runtime deployment, update the shadow task's
working directory to the new forecast runtime for future captures.

The same task also runs the practice qualifying-grid trial. Friday checks
start at **14:35 and 18:05 UK time** for Qatar and **10:35 and 14:05 UK time**
for Abu Dhabi. At each stage it reuses the PC's verified practice packet and
frozen forecast. A regularised model updates the pre-weekend qualifying
prior from clean laps matched on compound, tyre age and nearby running times.
The fixed-grid, sampled-grid and practice-grid arms share the race-pace
inputs, simulation budget and seed. It records unavailable stages when
practice evidence or coverage fails the capture requirements.

`outputs/practice_grid_trial/2026_archive_fit.json` pins the 2026 fit and
chronological diagnostic folds. The fit uses numeric qualifying order as
its target. `outputs/practice_grid_trial/latest_review.json` reports timely
Qatar and Abu Dhabi captures, full-field qualifying scores when available,
race scores from completed local classifications, and Fantasy results.
Race Workbench continues to score individual held-team decisions.

## Initial verified coverage

11 October 2026: 86 completed weekends across 2023–2026, 2,831 source records including the latest completed and current provisional official feeds, with driver and constructor coverage. This count can increase as the season progresses. The review evidence is under `outputs/fantasy_data/20261011/`.

The setup session controls also follow the schedule's session slots: standard weekends `PRE → FP1 → FP2 → FP3 → Q → R`, modern sprint weekends `PRE → FP1 → SQ → S → Q → R`, and historical sprint weekends in their original order.
