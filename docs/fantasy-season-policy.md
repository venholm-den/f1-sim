# Automatic Fantasy season policy

## What runs today

- The offline decision core chooses five drivers, two constructors, transfers, a 2x boost, and whether any eligible chip is worth using. It compares each chip's expected points net of transfer penalties against the normal lineup. Early in a season it reserves chips for a larger opportunity; the threshold falls toward the end. Thresholds are research defaults, not validated optimal timings.
- The season replay carries held assets, cash, the free-transfer carryover, and used chips separately for the autonomous policy and the no-chip control. It rejects unknown rules versions, out-of-order rounds and forecasts made after lock. It models a free first draft, two free transfers plus at most one carryover, a ten-point paid-transfer penalty, and no more than one chip per weekend. Wildcard transfer carry is conservatively treated as zero pending game-state verification; Limitless restores the original roster and bank and clears carry.
- Autopilot needs aligned driver-level Monte Carlo scores; No Negative needs forecasts with each scoring category floored separately and actual no-negative totals for fair evaluation. If the evidence is missing, it does not spend the chip. A triple boost is on a different driver from the regular boost. Final Fix is considered only in a verified post-qualifying window, uses remaining-session projections, carries over the outgoing driver's boost where applicable, and restores the pre-Fix lineup for next week.
- Replay-only. No account mutations, no automatic submissions, no live configuration or scheduled forecast changes. The rules implementation is explicitly labelled 2026. Do not activate it for 2027 before checking the official game.

## Qualifying and race pace experiment

From the main checkout:

~~~powershell
.\.venv\Scripts\python.exe -m scripts.fantasy_season_policy --year 2026 --simulations 1200
~~~

It reads verified archived FP2 and FP3 forecasts, historical qualifying form, clean comparable practice laps, and captured as-of Fantasy prices. It compares four arms: qualifying form only, short runs updating quali, incremental matched long runs updating race pace, and both. The underlying frozen race-pace baseline can already contain practice data; the long-run arm tests an incremental signal, not whether all practice data should be removed. Each arm uses the same simulator, matched seed, rules and prices. Frozen captures are never overwritten.

Qatar is currently one eligible weekend, not a season test. The simulator compared fresh drafts because no complete personal held-team history was available. On the no-chip FP3 comparison all arms scored 189, and the long-run change did not improve FP2 picks in the tested setup. Any chip-score differences are exploratory and do not establish when a chip should be spent.

## Stateful replay packet

~~~powershell
.\.venv\Scripts\python.exe -m scripts.fantasy_season_replay path/to/season.json --output outputs/fantasy_season_policy/season-replay.json
~~~

Input keys: rules_version ("2026"), total_rounds, and consecutive rounds numbered from 1. Each round includes forecast_at, lock, results_at, drivers and constructors (code/price/expected points), and actual by code. Optional draws contains aligned driver simulations; optional clipped and actual_no_negative contain category-aware expected and realised totals. Optional post_qualifying contains qualifying_end, forecast_at, next_scoring_start, expected_remaining and actual_remaining by driver code. The caller must verify official data provenance and supply only information that was available at each timestamp. The packet runner enforces chronology but does not authenticate arbitrary JSON input.

## 2027 readiness gates

- Verify Fantasy rules, chip mechanics and the official game lock schedule, including Sprint weekends. Secure automatic packet generation from published pre-lock practice/model outputs, observed prices and the correct Sprint versus standard scoring.
- Validate the first-weekend Sprint input path, the live No Negative category mapping and the post-Q Final Fix feed. If a live input is absent or stale, keep the last verified legal choice and do not spend a chip on guessed data.
- Save state atomically and reconcile each decision against the official game if an authorised, supported submission route is available. Never infer an applied lineup or spent chip from the local recommendation alone. This project does not have such a submission adapter.
- Compare full-season totals, transfer costs and unused chips against a no-chip control and a simple chip strategy. Tune only earlier data; reserve observations on new weekends for a separately identified test. Suggested deployment gate: positive net points on unseen weekends and no invalid or duplicate decisions in an end-to-end shadow run.

## Bahrain dress rehearsal

~~~powershell
.\.venv\Scripts\python.exe -m scripts.bahrain_rehearsal --output outputs/bahrain_rehearsal/my-run
~~~

The command uses the published Bahrain session times with synthetic timing, rosters, quotes and results. It assumes a Fantasy lock at Sprint start and uses 2026 scoring in the rehearsal processes. The comparison runs 15 minutes before the assumed lock. [Official Bahrain timetable](https://www.formula1.com/en/racing/2027/bahrain)

The rehearsal runs the forecast pipeline, saves the starting team, captures the pre-lock decision in a new process, retries from disk, and reconciles the saved lineups with the season scorecard after ingesting completed results. It covers a timely FIA Sprint grid with a grid drop and a pit-lane start, an FIA grid first seen at lock, timely Sprint Qualifying, results that miss the cutoff, a partial classification, and stale prices followed by a refresh. All scenario workspaces and the summary `rehearsal_report.json` go under the new output directory.
