# Phase 10 independent Fantasy scoring

Use the main checkout and [capture workflow](phase10-capture.md) to seal a schema 2 snapshot before lock. Choose one predeclared forecast per event. After the race, use an independently archived official market capture with a completed race status and published session points. A pre-lock capture, results still marked provisional, or a market missing a forecast driver or constructor cannot be scored.

## Score a live cohort

Set the two PowerShell variables to the chosen snapshot and official result manifest. Include every weekend in the cohort by repeating the pair argument.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.p10_track --pair $Snapshot $ResultManifest --output outputs/phase10/validation
~~~

The CLI creates a new output folder and refuses to overwrite an existing report. The exact output name above opts into Workbench discovery. Workbench uses `outputs/phase10/validation/pairs.json` to recheck the sources. Keep live snapshots under `outputs/phase10/snapshots` and results under `data/fantasy_market/captures` within this workspace. For a subsequent cohort, generate a fresh report directory, preserve the previous report, and retain the relative layout when publishing a replacement validation folder. Paths in the pair list are relative to the report folder except across drives.

The ledger contains one row per locked active asset and scoring scope. The weekend total includes sprint points. The separate sprint scope measures the component alone. Never add the scopes together. A driver who later became inactive stays in the sample if the same asset identifier and code have a result. Missing points fail the entire comparison instead of being replaced by zero.

- `ledger.csv` contains forecasts, actuals, signed errors and input hashes.
- `events.csv` summarizes each weekend by market and scope.
- `summary.csv` pools individual observations by year, market and scope. Positive bias means overprediction. MAE and RMSE are expressed in Fantasy points.
- `pairs.json` records the snapshot and result manifest paths for rechecking.

The verifier matches the snapshot content address, observation clocks, event identity, raw results, archived rows and versioned schedule. Local timestamps and checksums are evidence of file consistency. They cannot independently attest publication time, actual lineup submission or the absence of upstream forecast leakage.

## Synthetic smoke test

The two demo snapshots and stubbed post-race captures in `outputs/phase10/tracking/verified/pairs.json` exercised ordinary and sprint paths. These 99 synthetic observations cover 44 weekend driver scores, 22 weekend constructor scores, 22 sprint driver scores and 11 sprint constructor scores. They do not measure forecasting performance.

~~~powershell
.\.venv\Scripts\python.exe -m pytest tests/test_p10_track.py -q
~~~

Use `--demo` only with synthetic snapshots and result manifests explicitly marked synthetic. Keep these reports separate from live validation. No scoring command here retrieves external data or changes the scheduler.
