# Rolling two-week Fantasy planner

The planner is an offline experiment. It has no path to update a team or promote a strategy.

## Calling the planner

Use the current official market and a forecast for the following weekend. For each week supply event, round, drivers and constructors. Each asset needs code, points and price in millions, as in the existing team optimiser. Event numbers must be consecutive. Keep the asset universe constant across the two forecasts. Only supply estimates that were available at the time of the decision.

~~~python
from src.fantasy_horizon import plan_horizon

result = plan_horizon(
    [this_week, following_week],
    current=held_asset_codes,
    bank=0.6,
    free_transfers=2,
    carry_cap=1,
)
decision, conditional_next = result['steps']
~~~

The planner scores the top four current choices after penalties, plus the best with zero transfers, at least one unused free transfer, and no paid transfers. It then optimises next week's response to each candidate at next week's projected prices. The shortlist is approximate and can be widened. The response to each shortlisted team is exhaustive. Passing just one week gives the ordinary one-week optimum.

Every step reports assets, boost, transfers in and out, signed transfer penalty, expected points after penalties, remaining cash and free transfers available now and next week. Cash is carried unchanged between markets. Held assets revalue at the next market, determining purchasing power. The next allowance is the weekly grant plus unused transfers capped by carry_cap. The historical scenario assumes a two-transfer grant and one transfer of carry. The objective is the sum of net points, with no terminal cash bonus. Replan at the next lock. A price miss can make a conditional trade unaffordable.

## Reconstructed historical comparison

From the main checkout, choose an unused output folder.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.fantasy_horizon_replay --output outputs/fantasy_horizon/new-study
.\.venv\Scripts\python.exe -m pytest -q tests/test_fantasy_horizon.py
~~~

[Season totals](../outputs/fantasy_horizon/20261216/summary.csv) and [weekly decisions and sources](../outputs/fantasy_horizon/20261216/replay.json).

| Season | Weeks | One week | Two weeks, flat prices | Two weeks, price momentum |
|---|---:|---:|---:|---:|
| 2024 | 21 | 3,474 | 3,613 | 3,556 |
| 2025 | 21 | 4,048 | 3,838 | 3,798 |
| 2026 | 20 | 3,703 | 3,793 | 3,793 |
| All | 62 | 11,225 | 11,244 | 11,147 |

Flat prices gained 0.31 points per weekend and momentum lost 1.26 versus one week. Both struggled in 2025. These linked paths cover three seasons, with no independent evidence of a persistent edge. Keep the current policy.

- Every strategy starts round four with the same synthetic $100m roster based on the previous three results and current prices. All restart together if any held asset disappears. The reset counts (4, 2, 2) include each season's initial draft. This omits costs of handling midseason substitutions and interrupts compounding.
- Each strategy executes only the first step, then carries its actual cash, roster and transfer allowance to the next market. On the final round all use one-week planning with their own holdings. Scoring applies actual archived points, the selected boost and paid transfers. No chips.
- To isolate the planner, all strategies use the same simple projection. Average current price as a points prior, up to three previous rounds of non-Sprint points, and last season's same-named event for the same asset ID. For Sprint weekends add the mean of up to three past Sprint scores and one quarter of the price as a prior. Event names can change and asset IDs can change after team moves. Missing matches lose the circuit adjustment.
- Price momentum extrapolates half the average per-round change from the earliest of the last three available quotes within three rounds, capped at ±$0.3m and rounded to tenths. No current price-change field or next market enters the decision.
- The calendar and active rosters come from retrospectively reconstructed Fantasy Tools archives. The replay assumes their round prices and active statuses were available at lock. Corrections and publication times are unverified. This study tests planning under simple historical form forecasts. It does not measure the live simulator's performance or the user's own teams.

## Check a team's exposure to prices

Run this offline comparison with a fresh destination file. The [example input](../outputs/fantasy_horizon/scenario_input.json) uses a reconstructed team before Spain 2024. Supply two consecutive weeks of driver and constructor projections, current asset codes, bank in millions and available free transfers. The second week must contain estimates available at the first deadline. Omit rules to use the checkout defaults. Only pass historical rules for a matching season.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.fantasy_scenarios outputs/fantasy_horizon/scenario_input.json outputs/fantasy_horizon/my-comparison.json
~~~

The [example result](../outputs/fantasy_horizon/scenario_result.json) compares three opening choices. Each choice gets a fresh optimal response in Austria under both price assumptions, using its own cash and rollover. Gains compare two rounds under the same prices against taking the best immediate option and then optimising again.

For Spain the immediate optimiser swapped Ferrari for Mercedes and Ocon for Bottas. Under flat prices the planner deferred the driver change, leaving $0.8m and three free transfers. Its projected advantage of 3.09 points became a deficit of 8.67 under the price trend assumption. These are scenario estimates. The example was chosen to illustrate sensitivity.
