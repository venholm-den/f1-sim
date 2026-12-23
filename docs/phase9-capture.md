# Phase 9 • offline Fantasy evidence capture

Use the main checkout. Supply **two explicit manifests**, the independently recorded Fantasy lock with UTC offset and expected active field sizes. Use the official market archive's capture manifest and the matching prospective run's frozen manifest. The default manifest mode reads local files only. The separate refresh mode can fetch a new official quote. Neither mode starts a forecast or scheduled task.

## Historical example

~~~powershell
.\.venv\Scripts\python.exe -m scripts.p9_capture --capture data/fantasy_market/captures/20261205T070242847273Z_official_2026_23_7a9a81/manifest.json --forecast outputs/app_runs/20261205T120247Z_62dccf29/frozen/manifest.json --lock 2026-12-05T12:45:00Z --drivers 22 --constructors 11
~~~

The example pairs the 07:02 UTC Abu Dhabi official quote with a 12:03 UTC frozen FP3 forecast. The 12:45 UTC cutoff is a historical test proxy. This bundle was assembled after the event. Its inputs predate that cutoff. It does not establish that a recommendation was played, that quotes stayed unchanged or that inactive sales paid the listed price.

For a 2027 ordinary weekend, substitute the two corresponding paths, verified deadline and field sizes. Both inputs must be timestamped within seven days before the supplied lock. Data cutoff must precede or equal forecast creation. The official source, raw data, rows and frozen files are checked. For 2027 the collector must also have captured a versioned schedule and request timestamps. The deadline cannot follow qualifying. Sprint weekends with known sprint schedules are excluded because this summary lacks a separate Sprint forecast. Older archives without versioned schedules cannot independently confirm session type.

Output is a new exclusive-create JSON file under `outputs/phase9/snapshots`. Reusing the same evidence and deadline refuses to overwrite the original. The file records input hashes, capture times, assembly time, all listed prices and activity by asset ID, and Fantasy point forecasts for every active driver. Constructor prices and activity are included. Constructor predictions are outside this forecast contract. Filesystem permissions still apply. Keep source archives intact for later verification.

## Explicit pre-lock refresh

For a current ordinary weekend, set the variables below to a frozen prospective manifest, verified deadline with UTC offset and expected field counts. This opt-in command contacts the official feed and writes a new market capture through the existing collector. It does not use cached data if the request fails.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.p9_capture --refresh-official --forecast $ForecastManifest --lock $LockWithOffset --drivers $DriverCount --constructors $ConstructorCount
~~~

A failed bundle check may leave the raw capture in the market archive for audit. Refresh mode requires the current season and a pre-lock clock. Its integration test uses a simulated official endpoint. Actual 2027 availability is unverified.

## Isolated 2027 check

~~~powershell
.\.venv\Scripts\python.exe -m tests.test_p9_capture
.\.venv\Scripts\python.exe -m pytest -q tests/test_p9_capture.py
~~~

The synthetic feeder runs in a temporary workspace with a local fetch stub and simulated clock. It includes 22 active drivers, one inactive listing and 11 constructors. Only the labelled synthetic output remains in `outputs/phase9/demo`. Boundary, identity, roster, checksum and duplicate-write tests run without contacting the public feed. Real 2027 inputs remain unverified.
