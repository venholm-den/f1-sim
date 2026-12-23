# Run the Portable App

The active desktop app is a local web UI wrapped with pywebview and backed by Python services.

## Source Layout

```text
portable_app\web_main.py       # pywebview entry point
portable_app\web_backend.py    # Python API exposed to JavaScript
portable_app\web\index.html
portable_app\web\app.js
portable_app\web\app.css        # single Workbench stylesheet (Nocturne tokens)
src\app_services\              # config, validation, run, output, and model-signal services
```

## Run From Source

```powershell
python -m portable_app.web_main
```

Source runs use the same saved data folder as the packaged app,
`%LOCALAPPDATA%\RaceWorkbench`, whenever that folder exists, so both see the
same downloads, settings and results. The folder in use is printed at startup.
If it does not exist yet, the checkout's own `data`, `config` and `outputs`
folders are used as before. To choose explicitly:

```powershell
python -m portable_app.web_main --repo-workspace          # this checkout's folders
python -m portable_app.web_main --workspace D:\f1-data    # any other folder
```

The saved data folder starts with copies of the bundled run config and
reference CSVs (fantasy prices, track profiles, power units, FIA index). A new
release replaces a copy only while it is still exactly what was copied, which
`config/.bundled_seed.json` records. A file you edited, or the FIA index after a
sync, is kept. A copy from before this record existed is kept too; delete it to
take the bundled version on the next launch.

If FastF1 cannot load a session (not run yet, timing data not published, rate
limit, or no connection), the run stops with a plain-language reason under the
log instead of only a traceback. The full traceback stays in the log.

To open the app in your web browser instead of a desktop window, or to start it without opening a tab:

```powershell
python -m portable_app.web_main --browser
python -m portable_app.web_main --browser --no-open
```

The browser server listens on `127.0.0.1` only and prints its address.

For pywebview debug mode:

```powershell
python -m portable_app.web_main --debug
```

## Build the Windows Portable App

Install dependencies:

```powershell
pip install -r requirements.txt
pip install -r requirements-dev.txt
```

Build, giving each release a new name:

```powershell
.\scripts\build_portable_app.ps1 -Name RaceWorkbench-<date>-<label>
```

Output:

```text
dist\<Name>\<Name>.exe
```

This is a folder-style PyInstaller onedir app. Keep the whole `dist\<Name>\` folder, including `_internal`, together when sharing it. The script refuses to overwrite an existing release, so earlier builds are preserved. Without `-Name` it uses the default in the script (currently `RaceWorkbenchBeta-0.2.0-beta.2`), which fails if that build already exists.

The build bundles a staged copy of `portable_app\web` without the local-only McLaren model (`mcl39.glb`), so pilot builds keep to the no-branding rule while your copy stays in the checkout. The script stops with an error if any `.glb` file still reaches the release folder.

## What the App Provides

The top bar has eight sections. The **Workshop** menu on the right holds Data sources, Historical data, Model training, Settings and a link to the Simulink and Discord tools.

| Section | Pages |
| --- | --- |
| **Weekend** | Overview, Race setup, Practice, Qualifying, Weather & risk, Track map |
| **Predict** | Results, Model signals, Reliability, Tyre strategy |
| **Fantasy** | Starting team, best team within budget, Before team lock, [Fantasy Strategy Centre](fantasy-strategy-centre.md) |
| **Replay** | Session replay with [Race Theatre](race-theatre.md), Race review |
| **Championship** | Standings and title odds for the rest of the season |
| **Drivers** | Season form and team-mate head-to-heads |
| **Lab** | What if, Compare runs, Freeze a forecast, [Research](autonomous-research-lab.md) |
| **Accuracy** | Frozen forecasts scored against official results |

Number keys 1 to 8 jump between sections. Championship, Drivers and Replay read the local historical archive, so download the season in **Workshop → Historical data** first.

![Results](images/app/results.png)

## Bundled Data

The build script bundles:

- `config\`
- `data\`
- `assets\`
- `portable_app\web\`
- FastF1 package data
- pywebview/pythonnet runtime data

## App Icon

The logo lives in `portable_app\web\logo.svg` (top bar and browser tab). The Windows `.exe` and window icon is `assets\race_workbench.ico`, which `build_portable_app.ps1` passes to PyInstaller with `--icon`. After changing the logo, regenerate the `.ico` with:

```powershell
python scripts\make_app_icon.py
```

If `data\models\historical_finish_model.joblib` and `data\models\historical_dnf_model.joblib` exist before building, they are included in the portable app bundle.

## Smart App Control

Windows may warn about unsigned locally built executables. For wider distribution, use a signed release build or distribute source instructions until signing is in place.

## Fonts

The UI uses Barlow and Barlow Condensed, bundled as WOFF2 files in `portable_app\web\fonts\` (SIL Open Font License, see `fonts\OFL.txt`) and declared in `fonts.css`. They load from disk, so the app needs no internet access for its typefaces.
