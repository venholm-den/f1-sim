# Portable UI functionality audit

Updated 11 October 2026 with the attached Nocturne racing-red desktop design:
grouped navigation, workflow stages, setup cards, session buttons, simulation
presets, seed shuffle, bounded number steppers, Results drillthrough links and
key/all-column data previews. The app follows verified PC forecasts across
workspaces and updates results plus the default season/event/session; editing
setup pauses following. See [desktop-ui-and-pc-runs.md](desktop-ui-and-pc-runs.md).

The gaps below remain explicit; prototype confidence percentages and sample
forecasts have not been substituted for model outputs.

Rebuilt on 5 October 2026 against the five images under
`docs/mockups/portable-app/images`. The app now opens on the Weekend overview (see below).
Freezing a forecast is in the Lab and scoring it is on Accuracy. The Simulation
Centre remains available from the Menu for Discord and Simulink tools.

## Implemented and connected

Tyre Strategy now uses a reference-inspired driver stint chart with compound
colours, solid/dashed/dotted new/used/unknown set lines, recommended and alternative
plans, model-grid/team/stop sorting, stop totals and driver details. The full
recommendation table remains expandable. Saved recommendations do not contain
pit laps: the chart shows sequence, not lap duration or predicted pit windows.
Stop counts follow the displayed sequence, including historical adjustments.

Frontend data checks: `node --test tests/tyre_strategy.test.cjs tests/shell_focus.test.cjs tests/forecast_answers.test.cjs tests/fantasy_view.test.cjs tests/replay_events.test.cjs tests/insights_view.test.cjs`.

Replay (broadcast phase 5): a Race events list and scrub-bar pins show safety
cars, VSCs, red flags, track clear, pit entries, early stops and new fastest
laps, all derived from the saved timing. Click an event to jump just before it.
Keys: Space play/pause, ←/→ lap, Shift+←/→ 10 s, comma/full stop speed, Esc
clears the focused driver. The map labels the top three and the focused car.

Fantasy (broadcast phase 4): the picker comes first, under an answer row (best
team points, usual range, boost, spend or gain over your team) and a sticky
budget bar. Market chips show price and expected points and cycle through
picker decides, IN (locked) and OUT. A risk and reward scatter plots each
driver's expected points against the P10 to P90 spread of simulated scores, with
the best team in red. Projections and rules sit under "Show the maths".

Circuit Radar (December 2026): Weekend → Overview is now the Circuit Radar
screen and the whole app uses its look (light concrete by default, dark asphalt
under Settings → Appearance, saved in the app settings). The circuit outline comes
from downloaded telemetry, or from the bundled f1-circuits outline (MIT) when the
circuit has never been downloaded. Radar cells mark where places changed hands in
archived races at that circuit from 2022 onward: car positions are projected onto
the outline and order swaps are counted on a 1 s grid, leaving out pit laps,
non-green track status, gaps over 3 s and lapping. Each race counts equally.
A race whose cars sit more than 0.5% of a lap off the outline (median) is left out,
because its coordinates are shifted and its passes land in the wrong place. So is a
race whose position feed often stands still while the cars are lapping. Such a feed is never used to draw a
circuit either; the next good session or season supplies the outline. The outline shows first while past races are read. That is a timing-sample proxy,
not an official overtake count. With no archived race (or a bundled outline) the
cells fall back to the ends of the three longest straights. Results are cached in
outputs/radar_cache. The podium tower, Fantasy dock (T1/T2/T3 moves; Review & save
and Edit open the Fantasy page on that team), weekend outlook (how many points of
win chance each frozen session forecast moved, plus race-window rain) and the
side rails are read from saved files.

Weekend hub and answers (broadcast phase 3): the app now opens on Weekend →
Overview. Its answer row (favourite, contenders, championship leader, forecast),
quantile dots for the top four (each dot is 2% of simulated races), win chance,
the saved weekend briefing's UK session times and title odds are all read from
saved files; nothing is fetched to build it. Session times appear only once the
weekend briefing has run for that Grand Prix. Results opens with a computed
answer row (most likely winner, likely podium, widest range in the top 8,
favourite's retirement risk); run details, the finish heatmap, strategy, Fantasy
projections and insights sit under "Show the maths".

Navigation (December 2026): a top bar with five destinations (Weekend, Results,
Fantasy, Replay, Season) and a Menu that groups every other page under Run, Weekend
detail, Model, and Data and settings. There are no section tabs. Season joins the
former Championship and Drivers pages under one season selector. Keys 1–5 switch destination. Clicking a driver row in
any table or chart highlights that driver across the open view; Shift-click adds a
second driver, and Esc or the focus chip clears it. Replay keeps its own selection.

| Mockup area | Working functionality |
| --- | --- |
| Shell | Top bar with five destinations and a grouped Menu, event/session/model/weather context cards, responsive panels and original vector icons. |
| Race Setup | Season/event/session, simulation count, seed, baseline races, strategy history, overtaking difficulty, existing calibration/weather controls, live logs and measured runtime for new runs. Each manual run writes to a fresh folder. |
| Model candidates | Off by default and never saved between sessions. Switching on lets one Race Setup run use unpromoted engines and models (car agents, pair overtaking, safety cars, survival retirements, race-window weather, shared team noise, grid sampling, announced penalties, sprint, calibrated track profile). Choices are allowlisted in `src/app_services/model_candidates.py` and validated by the same `run_config` rules as the CLI; impossible combinations are disabled in the form. Candidate runs stay local, are labelled `· candidate` in run history and show badges on Results. With *Also run the established model* ticked (the default), Race Setup first runs the established model on the same seed, then the candidate, and opens Compare with the established run as A and the candidate as B. |
| Output switches | Snapshot, report images and raw-result choices are passed to the pipeline. Manual simulations never automatically send Discord messages. |
| Circuit | Resolved circuit identity and lap count, actual FastF1 telemetry outline when available, explicit missing-data states. Relocated races use the resolved venue. |
| Track Overview | Reads a complete lap from downloaded position telemetry for the selected season/event, without requiring a simulation first. Session fallback is labelled; PRE uses geometry only. Inspect downloaded telemetry opens that same map and archive lap/sector details. Mismatched years or circuit identities are withheld. |
| Data Sources | Four configured CSV cards with validation, row counts, file timestamps and paths; paged previews; external editor/folder actions; reload and validation; optional automatic reload; saved data directory. File timestamps do not prove upstream freshness. |
| Historical Data | Individual years/ranges; detailed FastF1 sessions from 2018 and Jolpica classifications from 1950; optional telemetry; cancellable/resumable workers, per-session provenance/checksums, storage/coverage inventory, paged previews and combined CSV exports. See `HISTORICAL-DATA.md` in the package. |
| Model Training | Select downloaded detailed seasons, check matched Q/R coverage, train separate finish/DNF candidates, cancel workers, review chronological held-out races and baseline metrics, and open saved model/provenance reports. No automatic activation. See `MODEL-TRAINING.md`. |
| Model Signals | Saved effective current-session blend, actual engine signal weights, quality/uncertainty metrics, driver signal distributions and existing model commentary. |
| Weather | Saved observations and five model multipliers; informational future race forecast capture with scheduled/+30/+60/+120-minute start windows, forecast provenance and ensemble coverage. |
| Reliability | Existing historical team/power-unit reliability inputs and modelled driver retirement risk. |
| Results | Win/podium bars, fifty futures (the run's first 50 simulated races from `sampled_races.csv`), finish-position heatmap, driver strategy estimates, fantasy projections, full summary and saved-run health. Run count and runtime are displayed only when recorded. |
| Championship | Drivers' and constructors' title odds from the current standings: leaders, points still available, title/top-3 chances, expected final points with a P10–P90 range, clinched/eliminated status and the remaining calendar. Uses archived race and sprint classifications, not a saved run. See `docs/championship-odds.md`. |
| Drivers | Season answers, points chart, team-mate head-to-heads (races both finished) and a season table, from downloaded race and sprint classifications. |
| Accuracy | Scored frozen forecasts with finish error and Brier skill against an even guess (win, podium, top 10), a predicted-against-actual scatter, and unscored forecasts with a Score button. A "Score on" switch shows finish error for all drivers or finishers only (retired drivers removed, the rest re-ranked); retirements show as hollow dots. A retirements panel sums each driver's forecast retirement chance over scored races against how often they really retired. An Archive replay panel, marked Retrospective, forecasts past races again from the historical library (qualifying plus earlier races, established settings, 2,000 simulations each) and scores them the same way, by season and race by race, with a starting-grid baseline. It runs as a background job, never enters the official record, and replaying the current season looks at races the official record also covers. |
| What if / Freeze a forecast | Lab tools: run Race setup against one changed setting or model candidate on the same seed and open Compare; check the next race and freeze a prospective forecast. |
| Compare | Completed manual and Simulation Centre probability runs; matched driver comparison with percentage-point deltas. Frozen forecasts are verified before comparison. Different input sessions are explicit in run labels. |
| Exports | Additive copies of existing CSVs, saved snapshots and images. Missing optional outputs produce a useful explanation. Existing frozen results remain unchanged. |
| Settings | Locally persisted setup/data paths/auto-reload; restore setup defaults; webhook configuration status without exposing its value. |
| Existing tools | Practice, qualifying and race detail views; post-race review; telemetry; verified opt-in Discord uploads and MATLAB/Simulink experiments in Simulation Centre. |

## Functionality the mockups imply but the engine does not yet support

| Gap | Current behaviour | Work needed |
| --- | --- | --- |
| Editable per-session signal weights, baseline decay and pace caps | Actual values/diagnostics are read-only. Existing calibration controls still work. | Run-scoped model configuration, validation and chronological accuracy evaluation before promotion. |
| Calibrated confidence percentage | Shows **Uncalibrated**; heuristic signal quality and uncertainty are available. | Evaluate probability calibration on chronological holdouts; define exactly which outcome confidence describes. |
| Safety-car probability | Shows **Unavailable**. A circuit reference prior is not a calibrated simulated probability. | Explicit safety-car occurrence/duration model and validation against race outcomes. |
| Wet-race probability and delayed-start probability | Conditional weather windows and regional ensemble wet-hour frequency are informational. Delay weights remain unknown and driver probabilities stay unchanged. | Circuit-scale weather calibration and a race-control delay model; validated integration into predictions. |
| Manual chaos/reliability overrides | Saved engine multipliers are shown read-only. | Isolated scenario configuration with clear assumptions; avoid modifying live prediction defaults. |
| Dry/wet/chaos probability presets | Compare actual completed runs. The mockup presets are not presented as working model scenarios. | Scenario-specific weather, disruption, reliability and tyre behaviour; reproducible matched-input runs. |
| Counterfactual tyre strategy win probabilities | Shows existing per-driver strategy estimates. No aggregate strategy win-rate claim. | Evaluate candidate strategies under the same simulated conditions. |
| Official tyre inventory / availability | Existing inferred new/used strategy labels remain. | Reliable per-driver tyre allocation and used-set inputs. |
| Interactive attribution radar / confidence gauges | Existing scores and commentary are shown. | A defined, validated attribution method rather than fabricated percentage contributions. |
| Fantasy scoring editor / current official rules | Displays project scoring constants and available prices/projections. | Versioned season rules and a run-scoped scoring configuration. |
| In-app CSV editing | Opens the configured file in the associated external editor. | Validated editable tables with backup/rollback. |
| One-click PDF/report export | Exports the image and data files already generated. | A composed export report and rendering/visual validation. |
| Cancellation of a Race Setup pipeline | Pipeline runs in the desktop process; wait for completion. Centre jobs retain cancellation. | Move manual pipelines into the existing cancellable worker architecture. |

## Limits and priorities

The appearance and data navigation are rebuilt; this is not evidence of improved
forecast accuracy. Previously archived outputs may lack runtime/simulation-count
metadata. They are not rewritten to invent it.

Prioritise run-scoped scenario controls and chronological validation, then
weather/delay integration, then calibrated confidence and strategy comparisons.
Cosmetic confidence gauges should follow a supported statistical definition.

This remains an unsigned local beta. Build/runtime acceptance on this computer
does not replace clean-Windows testing or establish public-release readiness.

### Fantasy Strategy Centre

Choose Baseline, Direct Fantasy, Historical form or 50:50 hybrid and run Historical example to compare the same synthetic team at US FP3 in 2026. Experimental models are available only in the example. They show how Direct and form each score the opening rolling move against keeping the same team and boost, after fees and before chips. The agreement count shows how sensitive the decision is to model choice.

Compare results opens archived season, matched transfer and race experiments. Season paths carry team decisions forward. The matched comparison resets holdings before each lock. Confidence intervals apply to those historical samples. Live settings stay unchanged.

Current planning requires a verified local forecast and fresh market. The first three rounds show rolling transfers. The advisory calendar compares all remaining rounds against the opening no-chip team. Prices hold at the fourth projected round beyond that horizon. Future Autopilot and No Negative slots use assumed reserves. Review Final Fix after qualifying. Mark spent chips before comparing.

The 2027 panel displays a dated audit bundled with the app. It cannot refresh markets, change the scheduler or activate a season.

### 2027 validation

Open Fantasy, then refresh the 2027 validation panel. The app checks the desktop and configured PC workspaces for outputs/race_shadow_2027 and outputs/fantasy_shadow_2027. Each child directory is a separate cohort. Keep rehearsal files outside those locations. Refresh reads local evidence only.

Race error differences favour the challenger when negative. Fantasy differences show the average change in points against Keep after transfer fees. Simulation and Direct cohorts, forecast stages, retirement sources and team slots stay separate. The Q specialist uses qualifying order and historical podium slot rates as benchmarks.

Scores are withheld for inconsistent local records. The archive checks detect damage and mismatched records. They cannot independently establish when a forecast was made. The shadow summaries lack the full probability and noise checks needed for promotion. Nothing in this panel enables a task or changes a live model.
