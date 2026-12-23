# Pre-lock F1 Fantasy lineup backtest

From the main checkout:

~~~powershell
.\.venv\Scripts\python.exe -m scripts.prelock_fantasy_backtest --year 2026
~~~

The command reads the existing practice-grid trial's archived FP2 and FP3 forecasts. It verifies each original forecast, model fit and practice packet, requires an official pre-lock quote, and uses the official completed Fantasy archive to score the chosen lineups. It is offline and does not edit captures, change the production model, submit teams, or post to Discord. Sprint weekends and unverified or incomplete input packets are not scored.

The three simulator policies use the frozen fixed-grid, sampled-grid and practice-grid projections. The recent-form baseline uses available official qualifying and race points from the three most recent earlier completed rounds, excluding Sprint points. Asset identities come from the official game. Each policy optimises the same roster, same prices and same team rules. It uses the latest valid capture within each session. FP2 and FP3 on the same weekend are not independent races.

If a Workbench held-team plan with an explicit 2x pick was saved by the forecast's availability time, the run compares against keeping that team, using its bank, free transfers and lock/exclude settings. Otherwise the comparison is a fresh $100m draft with a 2x pick. It does not fabricate transfer opportunities or call a draft your held team. Boost regret is measured against the best actual 2x pick within the selected team. Other chips and season-long budget effects are outside this benchmark.

By default reports are written to a new timestamped folder under `outputs/fantasy_backtest`. Add `--output` to choose an unused folder. The JSON records checkpoint lead time and source versions. The CSV lists selected assets, 2x picks, net points and separate driver and constructor point errors. Qatar's first checked result is in `outputs/fantasy_backtest/2026-qatar`.

## BoxBox comparison

Capture the current public projection before the Fantasy lock, using the **official** round number. Abu Dhabi 2026 is round 23 in the official schedule.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.prelock_fantasy_backtest --year 2026 --capture-boxbox 23
~~~

The capture keeps the expected points and source timestamps locally in `outputs/fantasy_backtest/boxbox`. It checks the season, race name, race date, publication timing and complete official Fantasy roster. The publisher's round number is kept for audit because the providers number events differently.

The FP2/FP3 replay uses the newest eligible snapshot already captured when each local forecast became available. It uses the same official prices, saved team, free transfers, boost rules and optimiser for all forecasts. The report shows BoxBox's published phase and the number of paired races and stages. A pre-practice forecast can serve as the latest available public forecast at a later checkpoint, with its phase visible. Missing snapshots leave the local policies scoreable. Keep is included when the archive contains a valid held-team plan and saved 2x pick by the checkpoint.

`final_prelock` in the JSON and `final_prelock_lineups.csv` compare the most recent eligible local and BoxBox forecasts at a shared cutoff **15 minutes before official lock**. The final comparison uses the newest official market quote and the latest held-team plan and recent form available by the cutoff. It requires the local forecast to cover the official roster at that decision time. It records the decision time, local forecast availability and external capture time separately. If BoxBox was captured after the local forecast but before the shared cutoff, it can be scored here. Use the FP2/FP3 output to measure what was actionable when each local forecast arrived.

The `paired_points` sections give net lineup points relative to each available comparison, with the race count and round-by-round differences. They preserve separate FP2, FP3 and final-cutoff results and distinguish held-team decisions from fresh drafts. A BoxBox comparison counts only when an eligible BoxBox forecast exists for the same decision.

Held-team replays also produce a `transfer_decision` using the fixed-grid control
to choose the lineups and each eligible local model to score those same options.
The Workbench shows the latest completed replay and lets you open its official
scores, including the practice-grid, recent-form and available BoxBox reference
lineups.

For the 2027 Bahrain Sprint opener, the Workbench comparison accepts a forecast from confirmed FP1 with Sprint points. The practice-grid backtest still covers standard weekends. Verify the official 2027 Fantasy rules and deadline before running a 2027 comparison, then rehearse FP1 data delivery and complete market capture ahead of the deadline. [Bahrain weekend schedule](https://www.formula1.com/en/racing/2027/bahrain) · [F1 Fantasy rules](https://fantasy.formula1.com/en/game-rules)

## Season coverage and Workbench advice

Run the scorecard against the archived Workbench forecasts and official market
and results captures:

```powershell
.\.venv\Scripts\python.exe -m scripts.fantasy_season_scorecard --year 2026
```

The scorecard writes a standalone HTML report, coverage CSV and JSON with the
as-of inputs, lineups and scores. Use `--teams-workspace` if the starting teams
were saved in a different workspace. It lists every round in the archived Fantasy
schedule and uses a shared decision time 15 minutes before lock. Separate groups
cover standard weekends, Sprints, fresh drafts and each saved team slot. A draft
has no Keep comparison. The report scores the available Workbench decision even
if a recent-form or BoxBox comparison is unavailable. Market quotes older than
the refresh interval are flagged, as on the manual Workbench screen. Constructor
sidecars are checked against the local file time and their checksums are recorded.
Newer forecasts use the constructor checksum in the frozen manifest. The
scorecard's boost section compares the Workbench 2× driver with the recent-form
pick among the same drivers, keeping the roster, transfers and penalties fixed.
When both FP2 and FP3 cover the full active market by the cutoff, the scorecard
also runs the same optimiser separately for each stage. Both branches use the
same pre-lock quote, team, budget and rules. The report records whether the
later forecast changed the assets or boost and how the realised net score changed.
Open **Fantasy → Review → Season evidence** in Workbench to browse each round, its
coverage and its available comparisons.

For 2027, capture confirmed FP1 with Sprint points on Sprint weekends and
confirmed FP2 or FP3 on standard weekends. Save the held roster, its current
boost, bank and free transfers and capture a complete official market before the
cutoff. Collect a timely comparison forecast where available and archive the
official completed points after the race. Verify the game's season rules and lock
before using a new season's results. [2026 Sprint lock example](https://www.formula1.com/en/latest/article/f1-fantasy-strategist-preview-your-guide-to-the-azerbaijan-bahrain-and-singapore-triple-header.NwohuVqzxV2nIP8cnVqy2)
