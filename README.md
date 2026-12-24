# Race Workbench (f1-sim)

Race Workbench is a local-first Formula 1 race forecaster and Fantasy planner for Windows. It loads FastF1 timing data, builds driver pace, grid and reliability signals, runs Monte Carlo race simulations and turns the results into win, podium and finishing-range probabilities, tyre strategies, championship odds and F1 Fantasy recommendations.

Everything runs on your own PC. There are no accounts, uploads or central servers. Race Workbench is an unofficial project and is not associated with Formula 1.

![Race weekend overview](docs/images/app/weekend-overview.png)

## Status

- **Current focus:** a free, invite-only **desktop pilot on 6 March 2027** (Windows app, local simulations, the Fantasy Strategy Centre, manually entered Fantasy teams and optional personal Discord). Hosted forecasts, accounts and a mobile companion come after the pilot. See the [2027 release plan](docs/release-plan-2027.md).
- **No paid plans in 2027.** F1 timing data is licensed for personal, non-commercial use, so the app stays free and unbranded. Team liveries and trademarks are kept out of pilot builds.
- **Live model defaults only change through promotion gates.** Experiments run as shadows and need at least six fresh races, a 5% lower paired RPS, no Brier regression and finish MAE no worse beyond noise. See [promotion lanes](docs/promotion-lanes-and-challenger.md).

## What the app does

The desktop app has eight sections, plus a **Workshop** menu for data sources, historical downloads, model training and settings. It uses the Circuit Radar look: light concrete by default, with a dark theme under Workshop → Settings → Appearance.

| Section | What you get |
| --- | --- |
| **Weekend** | The Circuit Radar overview (the circuit drawn with where places change hands, podium outlook, Fantasy moves and session-by-session forecast movement), race setup, practice and qualifying pace, weather and risk, and the track map. |
| **Predict** | Win, podium and finishing-range probabilities, model signals, reliability and tyre strategy for the saved forecast. |
| **Fantasy** | Best team within budget, the double-points pick, the pre-lock comparison and the Fantasy Strategy Centre. |
| **Replay** | Race Theatre, a 3D session replay with onboard cameras and telemetry, plus a race review of completed events. |
| **Championship** | Current standings and title odds from simulating every remaining race and sprint. |
| **Drivers** | Season form, points and team-mate head-to-heads from the local race archive. |
| **Lab** | What-if runs, run comparisons, frozen forecasts and the Research Lab. |
| **Accuracy** | Frozen forecasts scored against the official classification. |

| | |
| --- | --- |
| ![Results](docs/images/app/results.png) **Predict → Results.** Win and podium chances and each driver's likely finishing range. | ![Fantasy team](docs/images/app/fantasy-team.png) **Fantasy.** The best projected team within budget and the double-points pick. |
| ![Fantasy Strategy Centre](docs/images/app/strategy-centre.png) **Fantasy Strategy Centre.** A three-round transfer plan and chip options. The historical example works without an open market. | ![Race Theatre](docs/images/app/race-theatre.jpg) **Replay → Race Theatre.** A recorded race rebuilt in 3D with cockpit, chase and map cameras. |
| ![Championship](docs/images/app/championship.png) **Championship.** Standings and title chances, recalculated from the local archive. | ![Drivers](docs/images/app/drivers.png) **Drivers.** Points, form and team-mate head-to-heads. |

![What if](docs/images/app/what-if.png)

*Lab → What if: change one setting, run it against the same seed and compare.*

Screenshots were taken on 23 December 2026 from source with a local workspace holding the 2026 season (Singapore forecast, Qatar race replay).

## Quick start

You need Windows, Python 3.12 and an internet connection for the first FastF1 and Open-Meteo downloads.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Run the desktop app

Double-click **Launch F1 Sim.cmd**, or run:

```powershell
python -m portable_app.web_main
```

Source runs share the packaged app's data folder, `%LOCALAPPDATA%\RaceWorkbench`, when it exists. Use `--repo-workspace` for this checkout's own folders, `--workspace <folder>` for any other folder, and `--browser` to open the app in a web browser instead of a desktop window. See [Run the portable app](docs/portable-app.md).

### Run a forecast from the command line

```powershell
python main.py --year 2026 --event latest --session Q --n-sims 5000 --no-discord
```

`main.py` loads the session, builds current-session and recent-race features, adds grid, weather, race-control and reliability signals, runs the Monte Carlo simulation, then writes fantasy points, tyre strategies, a prediction snapshot for backtesting and report images under `outputs/`. See [Outputs](docs/outputs.md) and [Parameter reference](docs/parameter-reference.md).

### Build the Windows app

```powershell
pip install -r requirements-dev.txt
.\scripts\build_portable_app.ps1 -Name RaceWorkbench-<date>-<label>
```

The build writes `dist\<Name>\<Name>.exe` as a PyInstaller folder app. Builds never overwrite an existing release, so give each one a new name. Keep the whole folder, including `_internal`, together when you share it. The [Windows beta guide](docs/windows-beta.md) covers testing a packaged build.

## Forecasts and automation

- **Freeze a forecast** (Lab) saves an official pre-race forecast with its inputs, seed and cutoff so it can be scored later. Official forecasts use 100,000 simulations. What-ifs and changed-setting runs are personal and never count towards Accuracy.
- **Scheduled forecasts** can run hourly on a Windows PC, collect practice, refresh FIA grid documents and post to Discord if you opt in. See [Automated forecasts](docs/automated-forecasts.md), [FIA document sync](docs/fia-document-sync.md) and the [protected forecast runtime](docs/protected-forecast-runtime.md).
- **Discord** posting is optional. The webhook stays in a local `.env` file and is never bundled into a build.

## Repository layout

| Path | Contents |
| --- | --- |
| `main.py` | Command-line forecast pipeline. |
| `src/` | Data loading, features, simulation, Fantasy, reporting and app services (`src/app_services/`). |
| `portable_app/` | Desktop app: `web_main.py` (entry point), `web_backend.py` (Python API) and `web/` (HTML, CSS and JavaScript). |
| `scripts/` | Benchmarks, replays, data builders, the Windows build and automation installers. |
| `config/`, `data/` | Default run config and editable reference data (Fantasy prices, track profiles, power units, FIA index). |
| `tests/` | `pytest` suites and Node tests (`*.test.cjs`) for the web views. |
| `docs/` | Guides, model notes and research write-ups. Start at the [documentation index](docs/README.md). |
| `matlab/` | Optional MATLAB and Simulink lap-dynamics workbench. |

Generated folders such as `outputs/`, `build/`, `dist/`, `data/cache/`, `data/historical_library/` and `data/models/` are ignored by Git.

## Documentation

- [Documentation index](docs/README.md), every guide and study grouped by topic
- [Setup](docs/setup.md) and [development commands](docs/development-and-run-commands.md)
- [Architecture](docs/architecture.md) and [model design](docs/model-design.md)
- [Fantasy Strategy Centre](docs/fantasy-strategy-centre.md) and [Race Theatre](docs/race-theatre.md)
- [Accuracy improvements](docs/accuracy-improvements.md) and [simulation candidates](docs/simulation-candidates.md)
- [Data sources](docs/data-sources.md)

## Tests

```powershell
pip install -r requirements-dev.txt
pytest -q
node --test tests/*.test.cjs
```

CI runs both suites on pushes to `main` and on every pull request.

## Known limitations

- Tyre inventory is estimated from lap and stint data, not official FIA or Pirelli set tracking.
- Weather, race-control, reliability and tyre effects are conservative heuristics, not a full meteorological or circuit-specific model.
- Car reliability is inferred from recent result statuses and editable team and power-unit mappings.
- Fantasy value needs current prices; the app records weekly market captures locally.
- Race Theatre reconstructs the circuit and car positions from timing data. Steering, passing lines and scenery are illustrative.

## Data and attribution

Timing data comes from [FastF1](https://github.com/theOehrly/Fast-F1) and the F1 live-timing service, results from [Jolpica](https://github.com/jolpica/jolpica-f1) (CC BY-NC-SA) and weather from [Open-Meteo](https://open-meteo.com/) (CC BY 4.0). Circuit outlines for circuits you have not downloaded come from [f1-circuits](https://github.com/bacinger/f1-circuits) (MIT, `data/circuit_outlines`), and the Overpass fonts are under the SIL Open Font Licence. Formula 1 content is for personal, non-commercial use and raw timing data is never redistributed. See [Data sources](docs/data-sources.md).

## Licence

[MIT](LICENSE). See also [Contributing](CONTRIBUTING.md), [Security](SECURITY.md) and the [Code of conduct](CODE_OF_CONDUCT.md).
