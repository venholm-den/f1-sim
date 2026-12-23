# Phase 10 • Pre-lock Fantasy evidence

Schema 2 accepts a versioned official market capture and an explicit prospective Fantasy projection for the same race. Both local manifests are mandatory. Use the existing market collector to create quotes and retain all source files. This command reads local inputs and never starts the scheduler.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.p10_capture --capture $OfficialManifest --forecast $ProjectionManifest --lock $DeadlineWithOffset --drivers $ActiveDriverCount --constructors $ActiveConstructorCount
~~~

Supply an independently verified Fantasy lock with UTC offset. The program checks the deadline against the versioned schedule. Ordinary weekends require qualifying. Sprint weekends after 2026 require an explicit Sprint session and only accept PRE or FP1. A 2026 schedule may use the established Sprint alias. Check future rules and feed labels before operational use.

The prospective manifest must have category `prospective`, `created_at_utc`, and context keys `year`, `round`, `event`, `race_start_utc`, `data_cutoff_utc`, `session` and a Boolean `sprint`. Its `files` dictionary maps relative file names to SHA-256 checksums. Include `fantasy_projection.csv` with this exact header and one finite row per active driver and constructor. For example, a Sprint file could include these rows.

~~~csv
asset_type,code,regular_points,sprint_points
driver,D12,6,3
constructor,D24,12,6
~~~

Regular points cover qualifying and race. Sprint points exclude those components. Leave the final column empty on ordinary weekends. For Sprint weekends a numeric subtotal is required, including explicit zero where applicable. Both market totals include the Sprint subtotal exactly once. The separate Sprint maps preserve the breakdown. The forecast producer is responsible for scoring rules, model integrity and source timing. A Phase 9 driver-only summary is insufficient for this contract.

The collector checks raw quote, parsed rows, schedule, forecast files, market identity, complete active coverage, declared cutoffs and creation timestamps. Both inputs must be within seven days before lock. The bundle must be assembled before lock. A new content-addressed snapshot appears under `outputs/phase10/snapshots`. Repeating an identical bundle refuses to overwrite it. Host timestamps and checksums cannot independently prove prior publication or actual sale prices.

## Offline checks

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_p10_capture.py
.\.venv\Scripts\python.exe -m tests.test_p10_capture
~~~

The second command generates two labelled synthetic records under `outputs/phase10/demo`. Both use a temporary market archive with stub data, 22 active drivers, one inactive listing and 11 constructors. Only the fixture path bypasses the host-clock check. No live 2027 capture or forecast has been verified.

## Generating a rolling shadow forecast

Use the local projection producer before the lock if no separate schema 2 forecast exists. Supply the latest official quote and optionally repeat `--history` once per earlier completed official weekend. Do not mix multiple revisions of the same event. All inputs require versioned schedules, verified checksums and timestamps. The producer reads only the explicit revisions and returns a new projection manifest path.

~~~powershell
$ProjectionManifest = .\.venv\Scripts\python.exe -m scripts.p10_project --capture $OfficialManifest --history $EarlierManifest --lock $DeadlineWithOffset --drivers $ActiveDriverCount --constructors $ActiveConstructorCount
if ($LASTEXITCODE -eq 0) {
    .\.venv\Scripts\python.exe -m scripts.p10_capture --capture $OfficialManifest --forecast $ProjectionManifest --lock $DeadlineWithOffset --drivers $ActiveDriverCount --constructors $ActiveConstructorCount
}
~~~

The model `rolling_market_v1` groups by asset type and code. Its regular estimate averages the last five supplied active finishes after subtracting sprint points, plus one prior observation equal to the current numeric price in millions. With no history it uses that price. The sprint estimate averages the last three available sprint scores with one prior observation of 25% of the regular estimate. Missing required components in a completed active record stop the run. The output records the input manifest hashes. This is an uncalibrated shadow baseline. The creator and sealer must both run before the independently verified lock. Run `.\.venv\Scripts\python.exe -m pytest -q tests/test_p10_project.py` for the ordinary, sprint, rejection and immutable-output checks.
