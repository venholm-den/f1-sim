# Reconstructed held-team replay, 2024–26

These are synthetic one-week decisions. No new personal teams, market snapshots or prospective results were created.

The official archive still governs the live decision scorecard. This diagnostic uses Fantasy Tools round prices and outcomes, latest available historical FastF1 tables, current scoring code and historical rule overrides. Neither the original quotes nor the publication times of subsequent data corrections are certified. Session timestamps are checked against a proxy of qualifying or Sprint start minus 15 minutes. A timed session must have terminal status and a consistent UTC clock inferred from lap starts. Older sessions without either source are kept in a separate stage-only group. Bring no stage-only data into a timed comparison.

For each target weekend, a $100m synthetic team is picked at the **previous** round's prices using up to three rounds of points that precede that previous round. For a season's first draft only, asset price ranks the choices. The previous bank and boost are carried for one week. Target prices revalue the held lineup. Assume two free transfers, no chips and no season carry. Keep, free-only and unrestricted optimisation use the same prices and fixed held boost for Keep. Expect stronger competition from a recent-form team than a random one. This design does not measure multi-week value or reflect the actual user's selections.

The simulator uses five previous race baselines. Overtake models are fitted on the preceding season alone. Pit-stop estimates are bounded to earlier same-season rounds. Sprint pace uses FP1 and the latest complete, timely SQ order where possible. Standard weekends use FP3 or FP2. Eleven skips include season openers, roster or feature conflicts, unavailable timing and missing practice data. Skips and fallback reasons are recorded in each report.

## Reproduction

From the project root in PowerShell use a fresh output folder.

~~~powershell
$root = Join-Path outputs/expanded_history (Get-Date -Format 'yyyyMMdd-HHmmss')
foreach ($seed in @(42,123,777)) {
    $name = if ($seed -eq 42) { 'check01' } else { "seed$seed" }
    .\.venv\Scripts\python.exe -m scripts.expanded_history --workspace "$env:LOCALAPPDATA/RaceWorkbench" --output "$root/$name" --simulations 2000 --seed $seed
}
.\.venv\Scripts\python.exe -m scripts.expanded_history_review $root
~~~

[Per-weekend results](../outputs/expanded_history/paired_weekends.csv) · [Seed summary](../outputs/expanded_history/seed_summary.csv) · [Replay manifest](../outputs/expanded_history/check01/report.json)

## Results

Three seeds per event, 2,000 simulations per seed. The replay hashes, market sources, session inputs, checkpoints, held teams and skips agreed across runs. Each of the 60 scored events contributes once after averaging seed deltas. No source task or runtime changed. The code used for display diagnostics elsewhere in the project was edited concurrently, with the optimisation and lineup scoring functions unchanged.

| Evidence | Format | Weekends | Free-only vs Keep | Paid allowed vs Keep | Seed-dependent paid-allowed choices |
|---|---|---:|---:|---:|---:|
| Timed | Standard | 35 | −7.39 | −6.25 | 10 |
| Timed | Sprint | 12 | −11.86 | −14.64 | 3 |
| Stage only | Standard | 10 | +15.63 | +13.03 | 1 |
| Stage only | Sprint | 3 | −37.67 | −17.33 | 0 |

In the timed group, the unrestricted policy trailed Keep across each of seeds 42, 123 and 777. Standard deltas were −2.31, −7.74 and −8.69 points. Sprint deltas were −14.42, −14.75 and −14.75. Resampling whole weekend means 10,000 times gives approximate 95% intervals of −21.80 to +8.62 and −45.89 to +15.03 respectively. These overlap zero, and adjacent synthetic teams share history. Preserve Sprint Keep, collect fresh comparisons, and do not infer a general policy win.

## Keeping the team when seeds disagree

For each policy in paired_weekends.csv, replace the weekend gain with zero when choices exceeds one. This leaves the held roster and boost untouched on a disagreement. Average over all weekends within each timing and format group, including those zeros. Unanimous choices had identical realised scores across seeds. The [results](../outputs/expanded_history/keep_if_split.csv) are an exploratory follow-up on the same sample.

On timed standard weekends the paid-allowed policy moves from −6.25 to +2.80 points versus Keep (95% weekend bootstrap interval −7.86 to +13.57). On timed Sprints it moves from −14.64 to −11.33 (−40.83 to +15.92). Free-only ends at +0.17 and −8.33 respectively. Intervals use the same group ordering, 10,000 resamples and generator seed 20261216 as the original review. This simple unanimity rule differs from the Workbench warning, which also checks pooled gains and the primary optimum. Neither result justifies automatic switching.
