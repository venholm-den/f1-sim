# Converting pre-lock predictions into Fantasy scores

The combined candidate deserves prospective testing on standard weekends. Preserve the live defaults and Sprint Keep. The apparent standard-weekend improvement over the existing optimiser exceeds the improvement over simply holding, and 2025 underperformed Keep.

| Timed weekend | Policy | Combined net | Difference vs control (95% interval) | Difference vs Keep |
|---|---|---:|---:|---:|
| Standard (35) | Fresh draft | 162.46 | +15.01 (+1.60 to +29.61) | — |
| Standard | Free only | 150.36 | +7.75 (+0.10 to +16.42) | +0.36 |
| Standard | Paid allowed | 155.70 | +11.95 (+2.59 to +22.69) | +5.70 |
| Sprint (12) | Fresh draft | 169.89 | −13.08 (−36.83 to +6.97) | — |
| Sprint | Free only | 188.78 | +2.64 (−16.14 to +23.28) | −9.22 |
| Sprint | Paid allowed | 186.42 | +3.06 (−13.17 to +20.81) | −11.58 |

Recent qualifying alone improved standard drafts by 15.60 against control. Retirement alone lost 2.44 for paid-allowed standard teams and recent qualifying alone gained 10.30. The combined model's small additional gain over recent qualifying is uncertain. Standard paid-allowed gains against Keep were +11.89 in 2024, −6.69 in 2025 and +24.33 in the five eligible 2026 weekends. The 95% bootstrap interval against Keep spans −13.56 to +24.48 on standard weekends and −38.09 to +13.28 on Sprints.

## Protocol

The [expanded history](expanded-history.md) supplies 60 synthetic prior-round rosters, prices, boosts, bank and transfer allowances. Recheck the three input hashes, held plan, session timing and five preceding race keys before comparison. Use the [shared candidates](../scripts/combined_prelock.py) with 30 earlier races and the same price, weather, scoring, historical overtakes and pit-stop assumptions across all arms. On Sprint weekends use FP1 with a verified SQ grid where available. The Sprint simulator uses its own classification logic. There are 13 stage-only events reported separately. Even timed evidence checks a proxy deadline and cannot establish when corrections became available.

Run 2,000 draws per arm with seeds 42, 123 and 777. Each optimiser selects its lineup before lookup of realised asset points. Use actual scores with boost and signed penalties. A fresh draft starts from the season's base budget, so there is no comparison to a held roster. All 540 original held control decisions matched the archived assets, boost, projection and score. The initial replay raised a NumPy overflow warning while converting archived lap times. The loader now skips missing values during conversion and preserves their original rows as NaT. A [second full replay](../outputs/combined_fantasy/strict02/decisions.csv) with RuntimeWarning treated as an error reproduced all 2,880 decisions byte-for-byte. See also [race and Fantasy results on matched weekends](prelock-conversion.md).

Average across seeds per event, then weight each event equally. Intervals resample complete weekend differences 10,000 times. The control intervals use a generator seeded 20261216 across groups. For the additional paid-allowed comparison to Keep, resample the combined arm's vs_keep column in events.csv using the same initial seed separately per format. Overlapping historical inputs, inspected weekends and multiple candidate comparisons limit interpretation. No personal teams or live decisions were changed.

## Reproduction

Use a new output directory in the main checkout.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.combined_fantasy --workspace "$env:LOCALAPPDATA/RaceWorkbench" --output outputs/combined_fantasy/new-run
.\.venv\Scripts\python.exe -m scripts.combined_fantasy_review outputs/combined_fantasy/new-run
~~~

[Summary](../outputs/combined_fantasy/r1/summary.csv) · [Annual results](../outputs/combined_fantasy/r1/annual.csv) · [Weekend means](../outputs/combined_fantasy/r1/events.csv) · [Decisions](../outputs/combined_fantasy/r1/decisions.csv) · [Sources](../outputs/combined_fantasy/r1/protocol.json)