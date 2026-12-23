# Fantasy Strategy Centre

In the source Workbench, open **Fantasy → Chips and plan ahead**. Choose **Historical example** to explore a synthetic US Grand Prix team with three races remaining in view. It uses a reconstructed 2026 FP3 forecast, independent of personal teams and current market availability. The displayed seed agreement refers to the opening transfer plan and boost. Mark a chip as spent and rerun the example to compare the alternatives.

For **Plan my team**, enter five drivers, two constructors, a held double-points driver, bank and remaining transfers. Clear asset locks and exclusions. Set the used chips for the selected slot. These settings last for the session only. The panel does not contact a Fantasy account, save a decision or change the selected team. It invalidates results when inputs change or when a lock or quote expires.

## Reading the plan

- The current team's opening projection comes from an eligible local pre-lock forecast and a fresh official market. Independent-seed agreement describes the one-week optimiser where available. It does not estimate the probability of winning.
- The [rolling planner](fantasy-rolling.md) compares up to three consecutive rounds. The displayed path excludes chips. Compare its opening move and net points with Keep and one-week optimisation. Replan at every deadline. The later steps depend on predicted cash, transfers and prices.
- Later rounds use local calendar information, recent results, previous-season circuit form and [price estimates](fantasy-prices.md). Historical and official vendors use different identifiers, so the current view matches asset type and code. Missing observations fall back to price priors. Driver changes and code changes can reduce coverage.
- [Chip options](fantasy-chip-strategy.md) compare the best opening roster for each chip with the one-week no-chip optimum. A recommendation must cover a reserve for future use. Do not add this gain to a rolling plan. Using a chip can change the following team's cash and roster.
- Autopilot needs aligned draws. No Negative needs category-level evidence. New source forecasts saving Fantasy draws store the required means in the hashed draw archive. Older forecasts may lack them. Final Fix requires a post-qualifying forecast for remaining sessions and is available separately through the engine, outside this pre-lock panel.

## Reproduction

[Joint replay and limitations](joint-replay.md) covers the historical control and combined candidates. That replay used Triple Boost only and does not estimate the effect of every chip. The current view uses the model in the frozen forecast. The example uses the combined candidate.

The example was built from the joint replay with scripts.strategy_example and scripts.strategy_example_draws. The latter uses the historical library via --workspace. Both create their assets exclusively in a fresh destination. The example has 6,000 aligned driver outcomes and per-category No Negative estimates. Its driver means match the pooled projections. To test this view from the development checkout run

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_strategy_service.py tests/test_fantasy_chip_strategy.py tests/test_joint_replay.py
node --test tests/fantasy_strategy.test.cjs
~~~

## Chip guide and chip grid

The Chips and plan ahead pane opens with a **chip guide**: each chip's average gain per season against playing no chip, and when it pays, from the 2023 to 2026 replay study in `docs/fantasy-season-strategy.md`. Chips marked as used are struck through. After a plan runs, the **chip grid** shows the remaining rounds as columns and each planned chip under its round with its estimated gain. Below the grid, a bank value line prices $1m at about 1.7 points per remaining round, the study's estimate. The round-by-round list remains under **Round by round**.

## Drivers and constructors board

The This week pane lists every priced asset, with:
- expected points from the latest pre-lock forecast
- points per $1m
- a P10 to P90 points range from the simulation draws
- the estimated next-round price, from the same walk-forward price model as the season planner
- which of your teams hold it

The price is an estimate, not a probability. With fewer than 25 completed price observations this season, it holds the current price.

