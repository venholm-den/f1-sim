# Offline race validation for 2027

The runner reads supplied JSON packets and writes its own separate archive. It has no scheduling, posting, activation or promotion logic. It does not modify prediction trials or fetch data. No real 2027 race has been scored. The provided rehearsal uses invented rows and times solely to test the pipeline.

Run from the main checkout after placing each packet in an existing inbox. Use the same two directories on subsequent invocations. Use a new archive for a different suite. Keep old captures intact.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.race_shadow_2027 outputs/race_inbox_2027 outputs/race_shadow_2027/cohort1
.\.venv\Scripts\python.exe -m pytest -q tests/test_race_shadow_2027.py
~~~

The runner automatically pairs available final results with earlier captures on each invocation. It records one forecast per round and stage, one score per capture and one review per distinct archive state. Unchanged reruns preserve every existing byte. Source drift, changed inputs, incomplete fields, invalid timing and altered records fail closed. It pins the prediction, evaluation and runner code plus the season reference by SHA-256. Local checksums detect accidental changes. The clock, supplied schedule, input provenance and stage correctness require a trusted local producer. There is no external timestamp authority. Preserve the exact checkout for future scoring.

## Input contract

Use two-digit round keys such as R02-PRE.json, R02-FP2.json and R02-Q.json, followed by R02-result.json. The [synthetic inbox](../outputs/race_shadow_rehearsal/synthetic-r2/inbox) provides working templates. Never transfer these simulated inputs or captures into the real cohort.

- Every packet includes year, round, event, race_start and rows. Exact event names and the complete roster come from data/season_reference/2027.json. All timestamps must be ISO 8601 with explicit UTC offsets. The producer must supply verified session times. The reference contains local weekend dates only.
- Forecast packets also require stage, as_of, history_as_of, fp1_start, q_start, q_end and boolean all_cause. Use only confirmed earlier race data for history, before FP1 and no later than as_of. PRE accepts the seven days before FP1. FP2 requires a standard weekend, fp2_end and fp3_start and accepts only the interval between them. Q accepts the interval after qualifying ends and before the race. Both as_of and the local capture time must be inside the stage window.
- Supply exactly one row per Driver, with avg_finish, podium_chance and dnf_chance for the simulation. Probabilities are fractions. For PRE and FP2 add form_avg_finish, form_podium_chance, form_dnf_chance and estimated_grid, calculated as in [early forecasts](early-race.md). FP2 also requires podium_grid from the estimate without extra practice pace. For Q instead supply qualifying as a complete 1 to N order. Include retirement only when all_cause is true. That field is the independent all-cause retirement probability.
- Result packets require final set to true and published_at after race start. Each row contains Driver, actual_position and actual_dnf (0, 1 or null for an unknown outcome). Results require the complete numeric order. Keep the same final result packet available for traceability.

## Simple benchmarks

The runner also freezes a reference for every stage. PRE and FP2 use the supplied prior form forecasts. Q uses qualifying order, podium rates by slot and the simulation retirement risk. Each score includes vs_reference and each group includes mean_vs_reference. Negative values favour the ensemble. This comparison matters because the Q slot benchmark led on ranking and podium error in historical testing. The second synthetic rehearsal verified all three reference comparisons and repeat scoring.

## Reading reviews

Each review file contains a record with capture hashes, matched scores, paired differences and stage summaries. Negative differences favour the ensemble. Order MAE, mean finish MAE, podium Brier and retirement Brier each get one observation per completed stage. Unknown retirement labels are omitted from Brier scoring. The all-cause and fallback risk models remain separate. Counts and descriptive means cannot certify an improvement. Fresh evidence must be reviewed independently before considering deployment.

To repeat the isolated rehearsal, choose a new directory and run the fixture with its simulated clock.

~~~powershell
.\.venv\Scripts\python.exe -c "import runpy,pathlib; print(runpy.run_path('tests/test_race_shadow_2027.py')['rehearsal'](pathlib.Path('outputs/race_shadow_rehearsal/synthetic-r2'))['summary'])"
~~~
