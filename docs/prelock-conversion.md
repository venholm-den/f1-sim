# Race predictions and Fantasy returns

Use the [combined race study](combined-prelock.md) and [Fantasy replay](combined-fantasy.md) to check different objectives. Race accuracy and realised Fantasy points can move in opposite directions. Both studies compare recent qualifying history plus retirement risk with the same practice control. These are retrospective tests.

## Matched weekends

The overlap has 33 timed standard weekends and 12 timed Sprints. Match on season, round, event, format, timing evidence and GP practice stage. For a Sprint, SQ can inform the Fantasy Sprint grid while GP pace still comes from FP1. Each study averages its seeds within weekends. Race forecasts used 1,000 simulations per seed and Fantasy used 2,000. The match is between weekends, not individual draws.

| Format | Combined race loss vs control | Weekends | Paid-allowed gain vs control | Draft gain vs control |
|---|---|---:|---:|---:|
| Standard | Lower | 22 | +2.76 | +4.20 |
| Standard | Same or higher | 11 | +32.97 | +36.18 |
| Sprint | Lower | 10 | −0.13 | −13.60 |
| Sprint | Same or higher | 2 | +19.00 | −10.50 |

On standard weekends when race loss fell, the paid-allowed lineup beat the control 10 times, tied six times and trailed six times. Most of the aggregate points improvement came from weekends with no improvement in race loss. These groups depend on post-race outcomes and cannot be used to choose a model before lock. Track the Fantasy gain against Keep alongside race metrics on future frozen decisions.

[Matched results](../outputs/prelock_conversion/r1/summary.csv) · [Weekend comparisons](../outputs/prelock_conversion/r1/weekends.csv)

~~~powershell
.\.venv\Scripts\python.exe -m scripts.prelock_conversion outputs/combined_prelock/r1 outputs/combined_fantasy/r1 outputs/prelock_conversion/new-run
~~~

## Planning is a separate experiment

The [rolling replay](fantasy-rolling.md) uses historical form and [price estimates](fantasy-prices.md). Its results cannot be added to the combined simulator's Fantasy gains. Of its 259-point advantage for three projected rounds versus one, 45 points come directly from different Triple Boost bonuses at the chosen lineups. With the same selections and the 3× driver returned to the normal 2× slot, the incremental chip bonus equals the realised points of both boosted drivers added together. The three-round plan earned 47, 58 and 51 in those bonuses versus 38, 39 and 34. This accounting holds choices fixed and does not measure how re-optimising without a chip would change decisions.
