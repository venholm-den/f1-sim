# Combined pre-lock qualifying and retirement study

This offline study reruns the [practice benchmark](prelock-archive.md) with four matched configurations. It leaves the live model and automation unchanged.

## Method

Control uses the standard practice replay. Recent Q blends the practice grid with up to five earlier GP qualifying ranks. Retirement uses the previous 30 races to estimate all-cause retirement risk and distance before retirement, with completed-lap classification. Combined applies the same qualifying adjustment to the retirement features and retains completed-lap classification. All four share weather and overtaking conditions. The simulator receives no target qualifying or race result. Pace is held constant.

The [reference episodes](../outputs/prelock_archive/r2/seeds.csv) determine eligibility and cutoffs. Recheck each session against the reference proxy deadline and repeat all three earlier configurations before comparing the fourth. The replay checks agreement within 1e-10 on finishing, qualifying and pace rank errors, race loss and DNF, win and podium Brier. It fails on an unmatched episode. Race loss is mean absolute finish error plus top-ten Brier. Smaller is better throughout.

Use the 49 timed weekends for the primary comparison. The 16 stage-only weekends lack verified session clocks and are kept separate. The proxy deadline precedes qualifying or the Sprint by 15 minutes. Publication times of corrected data and original Fantasy lock times are unverified. This is a previously inspected historical sample.

Each configuration uses 1,000 simulations with each of seeds 42, 123 and 777. The 65 weekends give 780,000 simulations in total. Average within each weekend before resampling weekends 10,000 times for approximate 95% intervals. The intervals compare combined minus each reference, so negative values favour combined. They do not correct for multiple comparisons or shared prior histories.

## Reproduction

Run from the main checkout with a new output directory and the original reference available.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.combined_prelock --workspace "$env:LOCALAPPDATA/RaceWorkbench" --reference outputs/prelock_archive/r2 --output outputs/combined_prelock/new-run
~~~

[Summary](../outputs/combined_prelock/r1/summary.csv) · [Annual](../outputs/combined_prelock/r1/annual.csv) · [Intervals](../outputs/combined_prelock/r1/intervals.csv) · [Weekend data](../outputs/combined_prelock/r1/events.csv) · [Seed data](../outputs/combined_prelock/r1/seeds.csv) · [Protocol](../outputs/combined_prelock/r1/protocol.json)

## Results

The replay matched the three earlier configurations. Combined had the lowest historical mean race loss in each timed group.

| Metric | Standard control → combined | Sprint control → combined |
|---|---:|---:|
| Qualifying rank error | 4.465 → 3.563 (34) | 5.624 → 4.397 (11) |
| Finish error | 3.871 → 3.803 (37) | 4.272 → 4.111 (12) |
| Race loss | 4.058 → 3.987 | 4.495 → 4.325 |
| DNF Brier | .10068 → .09581 | .10262 → .09879 |
| Win Brier | .03981 → .03894 | .04674 → .04688 |
| Podium Brier | .08894 → .08835 | .10476 → .10343 |

Race loss fell 1.75% on standard weekends and 3.77% on Sprints. Paired differences were −.0710 (95% interval −.1189 to −.0249) and −.1692 (−.2615 to −.0835). Against recent Q alone the smaller gains remain uncertain, −.0025 (−.0479 to +.0424) and −.0563 (−.1527 to +.0300). The qualifying improvement comes entirely from recent Q.

Retain the live policy. Sprint win Brier rose slightly. The four timed 2026 standard weekends had worse loss, 3.232 → 3.283, as did the one timed 2026 Sprint, 3.275 → 3.309. Keep recent Q alone as a comparator in future prospective evaluations.
