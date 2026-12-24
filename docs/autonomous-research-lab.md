# Autonomous F1 Research Lab

The Research Lab runs reproducible qualifying experiments with the existing Monte Carlo engine. It can measure the sensitivity of a frozen prediction, compare paired accuracy against official classifications, and track preregistered races in a separate DuckDB registry.

## Local setup

From `C:\code_project\f1-sim`, create the research-only environment under the ignored `outputs/research_lab` directory. Its path file makes the existing project dependencies available, and DuckDB is installed into the research environment alone. The scheduled interpreter remains sealed.

```powershell
$labEnv = 'outputs/research_lab/.venv'
.\.venv\Scripts\python.exe -m venv --without-pip $labEnv
$labSite = Join-Path $labEnv 'Lib/site-packages'
Set-Content -Encoding ascii (Join-Path $labSite 'f1-sim.pth') (Resolve-Path '.venv/Lib/site-packages').Path
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: --no-deps --target $labSite -r requirements-research.txt
$labPython = Join-Path $labEnv 'Scripts/python.exe'
```

## Run the Las Vegas scenario

```powershell
$forecast = 'outputs/app_runs/20261121T195600Z_56ef9cd9'
& $labPython -m scripts.research_lab inspect $forecast
$run = & $labPython -m scripts.research_lab run $forecast | ConvertFrom-Json
& $labPython -m scripts.research_lab show $run.experiment_id
& $labPython -m scripts.research_lab run $forecast --verify-repeat
& $labPython -m scripts.research_lab export $run.experiment_id
```

The runner requires a pre-race Q snapshot with recorded aggregate-engine inputs, a matching full roster, consistent cutoff, verified checksums and matching simulator source and core package versions. It first reproduces the archived summary at the original seed and simulation count using the existing forecast parity check. Legacy snapshots and snapshots using experimental engine options are outside this adapter's supported input format.

The default run applies a 15% reduction to the archived grid-loss multiplier and runs both arms with seeds 42, 123 and 777. At 5,000 simulations per arm and seed, this produces 30,000 scenario simulations in addition to the parity check. Override these values with `--reduction`, `--seeds` and `--simulations`. The worker's wall-clock timeout includes parity verification and can be set with `--timeout`.

## Run a research cycle

```powershell
$labPython = 'outputs/research_lab/.venv/Scripts/python.exe'
$forecast = 'outputs/app_runs/20261121T195600Z_56ef9cd9'
$report = & $labPython -m scripts.research_lab cycle $forecast | ConvertFrom-Json
$report.findings
$report.discord_preview | ConvertTo-Json -Depth 8
```

The offline researcher proposes a bounded sensitivity hypothesis from the snapshot, the planner chooses the grid-loss scenario, and the reviewer checks the evidence references and matched protocol. The analyst uses the registered results to write a report with links by hash to the frozen evidence. The rules-based cycle runs locally. Reports and their validated Discord previews are also available for existing experiments through `report <experiment-id>`.

### Use the OpenAI-backed roles

With a project key saved as `OPENAI_API_KEY` in the Git-ignored `.env.research`, run the same cycle with `--provider openai`.

```powershell
& $labPython -m scripts.research_lab cycle $forecast --provider openai
```

The default model is GPT-5 mini. The researcher chooses a 10%, 15% or 20% grid-loss reduction, the reviewer can reject it before execution, and the analyst selects a driver and probability change from the paired results. The lab checks the proposed design and calculates every reported number locally. The API receives only the bounded design inputs and the driver-level probability deltas. The report records the model version, response IDs and token usage. With no provider option the CLI uses the offline rules, and prospective polling continues to use its preregistered protocol. [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs)

## Evaluate and compare official results

```powershell
& $labPython -m scripts.research_lab evaluate $report.experiment_id $scoreFolder
& $labPython -m scripts.research_lab compare $report.experiment_id $anotherExperimentId
```

Use an existing Workbench post-race score folder with `score.json`, `actual_results.csv` and `score_comparison.csv`. The lab requires a full-field FastF1 race classification and agreement between the two tables. A score linked to a sibling forecast can be used with `--official-forecast <sibling-forecast-folder>` when the archived manifests agree on the race and dates. A disqualification, unclassified or missing entrant, incomplete permutation, or lap-derived fallback makes the packet ineligible for full-field scoring.

The primary metric is full-position ranked probability score (RPS). Lower is better. The report also includes finish MAE, position log score, threshold RPS and win, podium and top-10 Brier scores. Comparisons require matching protocols and distinct races. Each race counts once after averaging its seeds. With multiple races the comparison reports a deterministic race bootstrap interval and estimates detectable effect sizes. Matched-seed Monte Carlo variation is shown separately.

## Track a prospective cohort

```powershell
$cohort = & $labPython -m scripts.research_lab register 'Q grid loss - 15%' | ConvertFrom-Json
& $labPython -m scripts.research_lab shadow $cohort.cohort_id
& $labPython -m scripts.research_lab cohort $cohort.cohort_id
```

The default protocol has a six-race evidence target. Register at least 48 hours before the scheduled race and before the qualifying snapshot cutoff. The registry pins the simulation and scoring methodology and records the inspection ledger at registration. `shadow` checks the existing local archive, selects the first eligible verified snapshot for each race, finishes the paired run before lights out, and scores it later when official classification is available. `capture <cohort-id> <forecast-folder>` accepts an explicit snapshot under the same eligibility checks. Run `shadow` periodically or at the two relevant points in the weekend. This workflow uses the local clock and the timestamps in the forecast archive.

Race targets measure evidence coverage. Review for a production model change stays with the existing promotion process.

## View in Race Workbench

Open **Menu → Research** to switch between driver comparisons, read evidence-linked findings and follow prospective cohort progress. The CLI publishes a read-only `outputs/research_lab/dashboard.json` alongside the registry. `publish` regenerates it. Workbench reads the current data workspace first and then the configured PC workspace, so the desktop environment can display the dashboard without DuckDB.

## Optional Discord delivery

`cycle`, `report`, `capture` and `evaluate` include a preview. To post a specific report, configure the separate research webhook as `F1_RESEARCH_DISCORD_WEBHOOK_URL` in the shell where you run `deliver <report-id>`. The registry reserves a receipt before calling the existing Discord transport. Repeating the command returns that receipt. Resolve an uncertain or interrupted receipt by checking the research channel before arranging another delivery.

## Read the results

The registry lives at `outputs/research_lab/research.duckdb`. It stores immutable snapshot and experiment specifications, lifecycle events, per-arm driver distributions and a result hash. The DuckDB coordinator owns the write connection while the simulation worker runs. Retrying an interrupted run records the previous interruption and commits the new results and completion event in one transaction. Running the same specification and execution provenance returns its existing result. Repeat verification recalculates the scenario and compares the result hash. [DuckDB concurrency](https://duckdb.org/docs/1.5/connect/concurrency)

`show` returns JSON with the execution provenance, lifecycle and driver comparisons. `export` writes a Parquet copy of the comparison view. Deltas are variant minus baseline. A negative expected-finish delta means the driver moves forward in the simulated order. Probability deltas are fractions, so 0.01 is one percentage point. The seed standard deviation describes the spread of the matched-seed deltas. One seed yields a null standard deviation.

For a focused regression with DuckDB enabled, run `& $labPython -m pytest -q tests/test_research_lab.py`. The shared project environment can run the schema and engine tests, with the DuckDB registry test skipped there.

## Audit pre-lock coverage

The **Fantasy pre-lock forecast coverage** panel shows which stages have a verified frozen forecast before the archived official Fantasy deadline. Expand a round to see its deadline, forecast finish times, input cutoffs and exclusions. It checks calendar identity and race start, requires prospective snapshots, and requires recorded completion for each practice or Sprint Qualifying stage. The latest eligible snapshot per stage is shown. A forecast that finishes at the deadline is excluded, including when its data cutoff was earlier. Coverage measures snapshot availability. Fantasy team decisions and accuracy scores use their own evidence.

Run the same audit as JSON in the ordinary project environment. It reads the local archive and does not run simulations or update the Research Lab registry.

```powershell
.\.venv\Scripts\python.exe -m scripts.research_lab prelock-audit
```

Use `--workspace <folder>` for another archive and `--calendar-workspace <folder>` when the official Fantasy calendar is stored in a separate workspace.
