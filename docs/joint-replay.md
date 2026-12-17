# Joint Fantasy replay

The best of the four paths was the current practice control with a three-round planner. The combined qualifying and retirement model with three-round planning gained 607 points against one-round control but trailed three-round control by 286. Retain the live defaults. These are retrospective paths through reconstructed prices, rosters and deadlines. No personal teams were used.

| Season | One control | One combined | Three control | Three combined | Joint gain against one control |
|---|---:|---:|---:|---:|---:|
| 2024 | 3,716 | 3,503 | 3,789 | 3,532 | −184 |
| 2025 | 3,220 | 3,804 | 3,805 | 3,643 | +423 |
| 2026 | 3,537 | 3,735 | 3,772 | 3,905 | +368 |
| Total | 10,473 | 11,042 | 11,366 | 11,080 | +607 |

Changing the model alone gained 569 points, extending the horizon alone gained 893, and the interaction was −855. Most of the interaction came from 2025. Gains cannot be added across studies. Model changes alter later roster, cash, chip and transfer options.

## Method

1. Reconstruct the [combined Fantasy cohort](combined-fantasy.md) at 60 origins. Use the same qualifying and retirement challengers, Sprint evidence, prior-only features, scoring and weather assumptions. Average projected asset points equally over seeds 42, 123 and 777 with 2,000 simulations per seed and model. Each arm optimises the pooled means. Its [asset estimates](../outputs/joint_replay/r1/forecasts.json) contain no realised scores.
2. Begin in round four with identical synthetic teams based on current prices and earlier results. Run each strategy through the remainder of each season. The 62 rounds include 44 with verified practice completion before a deadline proxy. At the 11 stage-only and seven missing origins all strategies use historical form instead of practice projections. In these fallback rounds the cash, roster and chips inherited from earlier decisions may still differ.
3. The [rolling planner](fantasy-rolling.md) sees simulation points only in the current timed round. Future weeks use earlier form, circuit history, calendar format and [projected prices](fantasy-prices.md). The horizon shortens at season end. Execute the first step, apply the locked boosts and fees to archive outcomes, and carry cash, rollover and ownership. Each path used Triple Boost once per season. No other chips enter this comparison.
4. All paths restart together if a held asset disappears, retaining spent chip status. Eight starts include the three opening drafts. The roster resets and point inputs differ from the prior rolling study. There is no clean comparison of totals between those studies.

Against one-round control, the joint path gained 462 on 33 timed standard rounds and lost 34 on 11 timed Sprints. The 18 fallback rounds contributed the other 179 points. Season linkage, the small sample and archival corrections preclude independent race-level inference.

[Annual comparisons](../outputs/joint_replay/r1/paths/annual.csv) · [Event differences](../outputs/joint_replay/r1/paths/events.csv) · [Decisions](../outputs/joint_replay/r1/paths/replay.json)

## Reproduction

From the project root with expanded history and combined Fantasy evidence already available, choose fresh output folders.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.joint_forecasts --workspace "$env:LOCALAPPDATA/RaceWorkbench" --output outputs/joint_replay/new-study
.\.venv\Scripts\python.exe -m scripts.joint_replay outputs/joint_replay/new-study outputs/joint_replay/new-study/paths
~~~
