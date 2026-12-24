# Documentation index

Every guide and study in this folder, grouped by topic. Start with **Using the app** if you are new. Dated studies record what was tested at the time; they do not change live defaults unless a later note says the change was promoted.

## Using the app

- [Setup](setup.md): Python environment, local configuration and Discord settings
- [Run the portable app](portable-app.md): run from source, workspaces and the Windows build
- [Windows beta](windows-beta.md): testing a packaged build
- [Desktop redesign and PC forecast updates](desktop-ui-and-pc-runs.md)
- [Portable UI functionality audit](portable-ui-functionality.md)
- [Simulation Centre](simulation-centre.md): forecasts, scoring and Simulink tools
- [Historical Data page](historical-data-library.md) and [training from downloaded sessions](model-training.md)
- [Fantasy Strategy Centre](fantasy-strategy-centre.md)
- [Race Theatre](race-theatre.md): 3D session replay
- [Championship odds](championship-odds.md) and [championship replay](championship.md)
- [Autonomous Research Lab](autonomous-research-lab.md) and [one-race benchmark](research-race-benchmark.md)

## Running and automation

- [Development and run commands](development-and-run-commands.md)
- [Automated forecasts on Windows](automated-forecasts.md)
- [Protected forecast runtime](protected-forecast-runtime.md)
- [FIA document sync](fia-document-sync.md)
- [Fantasy deadline automation](fantasy-deadline-automation.md)
- [Local workspace](local-workspace.md) and [local research swarm](local-swarm.md)
- [Output hygiene](output-hygiene.md) and [backtest Discord output](backtest-discord-output.md)

## Release and planning

- [2027 free pilot release plan](release-plan-2027.md): desktop-only pilot on 6 March 2027
- [2027 opener readiness](readiness-2027.md)
- [Strategy Centre build, 17 December 2026](strategy-centre-release.md)
- [Forecast publication contract (v1)](forecast-publication.md) and its [schema](schemas/)
- [Follow-up, 23 October 2026](project-next-steps-20261023.md) and [project review fixes](project-review-fixes.md)

## Architecture, data and outputs

- [Architecture](architecture.md)
- [Model design](model-design.md) and [parameter reference](parameter-reference.md)
- [Data sources](data-sources.md), [data fields and inputs](data-fields-and-inputs.md) and [data-source roadmap](data-source-roadmap.md)
- [Reference data](reference-data.md), [recent baseline data](recent-baseline-data.md) and [prediction data enrichment](prediction-data-enrichment.md)
- [Circuit identity](circuit-identity.md) and [circuit calibration](circuit-calibration.md)
- [Outputs](outputs.md)
- [MATLAB and Simulink validation](matlab-simulink.md) and [first Simulink review](matlab-first-review.md)

## Race model accuracy

- [Accuracy improvements and validation](accuracy-improvements.md): the main record of benchmarks
- [Promotion lanes and the season challenger](promotion-lanes-and-challenger.md): the gates a candidate must pass
- [Prospective prediction trials](prospective-prediction-trials.md)
- [Simulation candidates](simulation-candidates.md), [simulation gap tests](simulation-gap-tests.md) and [simulation count](simulation-count.md)
- [Multi-score tuning](multi-score-tuning.md) and [pace uncertainty](pace-uncertainty.md)
- [Qualifying, pace and retirement revision](model-accuracy-revision.md)
- Qualifying: [Q grid calibration](q-grid-calibration.md), [qualifying pace follow-up](qualifying-pace-followup.md), [qualifying specialist](qualifying-specialist.md), [grid influence](grid-influence.md)
- Race stages: [stage ensemble](stage-ensemble.md), [race ensemble](race-ensemble.md), [race stage benchmark](race-stage-benchmark.md), [early race](early-race.md), [sprint specialist](sprint-specialist.md)
- Retirements: [retirement calibration review](retirement-calibration-review.md), [retirement decision study](retirement-decision-study.md), [grid-slot retirements](season-grid-retirements.md), [form and retirement shadows](form-and-retirement-shadows.md)
- Other candidates: [single degradation](single-degradation.md), [pair overtaking](pair-overtaking.md), [car agents](agent-layer.md), [race weather and delayed starts](race-weather-and-start-delays.md), [historical predictive factors](historical-predictive-factors.md), [predictor validation recovery](predictor-validation-recovery.md)
- 2027 validation: [race shadow](race-shadow-2027.md) and [Fantasy shadow](fantasy-shadow-2027.md)

## Fantasy research

- Prices and data: [Fantasy prices](fantasy-prices.md), [weekly data archive](fantasy-data-archive.md), [2026 audit](audit-fantasy-2026.md)
- Pre-lock forecasts: [practice grid blend (2027 candidate)](prelock-accuracy.md), [pre-lock backtest](prelock-fantasy-backtest.md), [pre-lock archive](prelock-archive.md), [pre-lock conversion](prelock-conversion.md), [combined pre-lock](combined-prelock.md), [phase two pre-lock](phase-two-prelock.md), [adaptive models](adaptive-models.md)
- Projections: [direct Fantasy](direct-fantasy.md), [direct shadow](direct-shadow.md), [combined Fantasy](combined-fantasy.md), [hybrid Fantasy](hybrid-fantasy.md), [unified hybrid](unified-hybrid.md), [non-classification experiment](fantasy-nc-experiment.md)
- Transfers: [rolling planner](fantasy-rolling.md), [horizon planner](fantasy-horizon.md), [matched transfers](matched-transfers.md), [transfer thresholds](transfer-thresholds.md), [transfer challenge](transfer-challenge.md), [optimiser stability](fantasy-stability.md), [season policy](fantasy-season-policy.md)
- Chips: [six-chip strategy](fantasy-chip-strategy.md), [six-chip replay](six-chip-replay.md), [dynamic chips](dynamic-chips.md), [chip guard](chip-guard.md), [Final Fix thresholds](fix-challenge.md)
- Season strategy: [budget building and chip timing](fantasy-season-strategy.md)
- Season replays: [joint replay](joint-replay.md), [unified replay](unified-replay.md), [expanded history](expanded-history.md), [hybrid dynamic](hybrid-dynamic.md), [dynamic hybrid 2026](dynamic-hybrid-2026.md)
- 2026 replay scoreboards: [Codex and Claude replay](swarm-2026.md), [5,607 points](swarm55.md), [5,682 points](target57.md), [forecast coverage](coverage55.md), [portfolio flexibility](portfolio55.md), [adaptive weighting](weight55.md)

## Platform phases

Each phase records one round of Fantasy and forecast evaluation.

[Phase 2](platform-phase2.md) · [Phase 3](platform-phase3.md) · [Phase 4](platform-phase4.md) · [Phase 4B](platform-phase4b.md) · [Phase 4C](platform-phase4c.md) · [Phase 4 consolidated](platform-phase4-final.md) · [Phase 5](platform-phase5.md) · [Phase 6](platform-phase6.md) · [Phase 7](platform-phase7.md) · [Phase 8](platform-phase8.md) · [Phase 9](platform-phase9.md) and [capture](phase9-capture.md) · [Phase 10](platform-phase10.md), [capture](phase10-capture.md) and [scoring](phase10-track.md) · [Phase 11](platform-phase11.md) · [Phase 12](platform-phase12.md) · [Phase 13](platform-phase13.md)

Phase 1 is an HTML report: [platform-phase1.html](platform-phase1.html). The [phase4](phase4/) folder holds that phase's briefs and review scripts.

## Design

- [Design system](design/design-system.md), [design audit](design/design-audit.md), [research](design/design-research.md), [concepts](design/design-concepts.md), [comparison](design/design-comparison.md) and [implementation roadmap](design/implementation-roadmap.md)
- [Portable app mockups](mockups/portable-app/)
- Current app screenshots are in [images/app](images/app/)
