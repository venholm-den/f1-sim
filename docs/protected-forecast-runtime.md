# Protected local forecast runtime

## 2027 baseline lock, 24 December 2026

Kyle approved locking the 2027 model on the current defaults. The live sealed
runtime is `C:\code_project\f1-sim-runtimes\20261224-2027-baseline-r2`, built
from `main` at `d0f22a4` after PR 118. Its defaults are ten baseline races, the
`season_grid_dnf_v1` retirement model, the fitted Driver of the Day weights,
the Q profile below and, from PR 118, the `practice_blend_v1` pre-lock grid.
Its trial suite `20261224T041120454326Z_8092da51` starts with no captures and
excludes 137 inspected races. The offline grid-influence benchmark rerun on the
same day kept `active_times_125` for every stage, and its source pins still
match. This is a baseline and not a promotion. A better model can replace it
before the 20 February freeze as a new sealed version.

The first lock, `20261224-2027-baseline-r1` from `4c01f0f`, is kept sealed for
rollback. It predates the practice grid.

`F1 Sim - Fantasy Pre-lock` runs every two minutes from r2. `F1 Sim - Session
Forecast` points at r2 but stays disabled until Kyle chooses a start date. If it
were enabled now, the next hourly run would freeze the Bahrain PRE forecast
months early and post it, and a stage is only forecast once. Task exports, test
logs, verification and the read-only checks are under
`outputs/model_rollout/20261224-2027-baseline` and `-baseline-r2`. The
read-only check found F1 sign-in without saved credentials, so renew sign-in
before round 1.

## Earlier deployments

As deployed on 21 November 2026, the scheduled working directory is
`C:\code_project\f1-sim-runtimes\20261121-q-loss-r2`. Its Q-only
`q_no_direct_or_long_run_v1` model was explicitly selected by the user from
the retrospective audit; this does not represent passing fresh-data promotion
gates. PRE/practice settings, hourly schedule and delivery options are retained.
The matching four-arm successor suite starts with no scored race stages.
Deployment, approval, hashes and the original task/config backups are under
`outputs/model_rollout/20261121-q-loss-r2`. The previous
`20261121-fia-r1` runtime remains sealed for rollback; restore its backed-up
development suite pointer together with its scheduled task action. Frozen
forecasts and receipts are never restored, edited or resent as part of rollback.

Development remains in `C:\code_project\f1-sim`. Scheduled forecasts can run
from a separately named source snapshot under `C:\code_project\f1-sim-runtimes`.
This prevents ordinary checkout edits and merges from changing the scheduled
model or invalidating its source-pinned shadow suite.

For the 2027 restart, verify sign-in and 2027 timing schedule availability in the
protected runtime using `scripts.forecast_runtime run` with the established
environment file and `--check-only`. Then rehearse Bahrain's Sprint weekend
with confirmed FP1 data. On 9 December 2026, the protected runtime verified and
renewed F1 sign-in passed a historical timing request. The live eligibility
check still found no 2027 race start in the available FastF1 schedule backends.
The main scheduled task was disabled at the time.

Each snapshot copies tracked code/resources and explicitly selected local
control JSON files. It shares `data` and `outputs` with the original workspace
through Windows directory junctions. Existing frozen forecasts, receipt paths,
locks, archives and duplicate-delivery decisions therefore remain in place.
No credentials or archives are copied. The task selects the original ignored
environment file by absolute path.

`scripts.forecast_runtime` verifies source/resource/config hashes, installed
dependency versions, the interpreter, shared directory targets and the enabled
prediction suite before importing the hourly automation. Edited code, added
modules, changed control files or dependency drift cause a nonzero exit before
any collection or delivery. Data and output files are intentionally mutable;
their existing snapshot/suite checks still apply. This is accidental-change
protection, not a security boundary against someone who can edit the manifest.

## Prepare a new version

First run the Python and JavaScript regressions in the development checkout.
Review source changes and consolidate previously inspected race identities,
including completed shadow scores and archive replays, in an append-only JSON
report with an `inspected_races` field. Never call these outcomes fresh.

```powershell
.\scripts\prepare_forecast_runtime.ps1 `
  -RuntimePath C:\code_project\f1-sim-runtimes\NEW_VERSION `
  -InspectionReport C:\code_project\f1-sim\outputs\baseline_recovery\NEW_AUDIT\inspection.json
```

The script refuses an existing destination. It registers a successor of the
four-arm suite using the same ensemble, grid mappings, seeds and budgets. The
old suite/captures remain immutable; the new cohort starts at zero scored
races. This does not promote a model or combine the cohorts' sample counts.
Use `-AdditionalSourceFiles` to name required uncommitted Python modules
individually. The preparer checks these paths against Git's non-ignored files.
If a grid-influence source changed, rerun its offline benchmark and supply the
new candidate with `-GridCandidate`. Include the benchmark report in
`-InspectionReport`. Renewal requires the same grid mapping for every stage.
The predecessor configuration is retained in `outputs/prediction_trials/config_backups`.
An invalid independent form/risk suite remains blocked pending its own source
benchmark; this preparation does not bypass that separate registration gate.

Seal verification and a read-only eligibility check, from the new runtime:

```powershell
C:\code_project\f1-sim\.venv\Scripts\python.exe -m scripts.forecast_runtime verify
C:\code_project\f1-sim\.venv\Scripts\python.exe -m scripts.forecast_runtime run `
  --env-file C:\code_project\f1-sim\.env.automation --check-only
```

The interpreter/environment is shared with development to avoid reinstalling
packages. Its installed dependency versions are sealed and checked at every
run, so upgrades require a deliberately tested new runtime. The snapshot does
not protect against edits made while an already-running process is importing
code. Treat sealed folders as immutable; use a new version for every change.

## Scheduled task deployment and rollback

Before changing routing, export the current task XML and record its state,
action, triggers, settings and principal. Do not interrupt a running task.
Preserve the existing trigger, user, schedule, simulation count and posting
options. Change only the action's working directory and module:

```text
Execute: C:\code_project\f1-sim\.venv\Scripts\python.exe
WorkingDirectory: C:\code_project\f1-sim-runtimes\NEW_VERSION
Arguments: -m scripts.forecast_runtime run --n-sims 100000 --discord --env-file C:\code_project\f1-sim\.env.automation --post-race --weekend-briefing
```

These posting options reflect the existing local task; they are not defaults
for a new installation. Re-read the action and verify all other task fields
against the export. Do not manually run an upload to test routing. A later
scheduled result is operational evidence distinct from the read-only check.

Rollback restores the previous action, recorded alongside the exported XML,
without deleting the new snapshot or modifying frozen evidence. Restore a
matching backed-up suite pointer if returning to an earlier protected runtime;
never edit a suite's source hashes in place.

Keep the development suite pointer aligned with the runtime's new pointer
after deployment, backing up the prior file. Later development may invalidate
the checkout's own suite read without invalidating scheduled collection; use
the protected runtime's verification command for its actual status.
