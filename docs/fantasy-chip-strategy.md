# Six-chip strategy comparison

The offline engine uses the [local season model](fantasy-season-policy.md). It can evaluate all six chips and settle a chosen strategy against supplied results. It cannot submit a lineup, verify account inventory or confirm future rules. Treat unused inventory and availability as scenario inputs.

## Pre-lock analysis

~~~python
from src.fantasy_chip_strategy import chip_strategy, settle

report = chip_strategy(
    week, current=held_codes, bank=0.7, free_transfers=2,
    rounds_left=8, played=5, used=['wildcard'],
    draws=driver_draws, clipped=category_floored_means,
)
selected = report['selected']
outcome = settle(report, selected['chip'], actual_scores, no_negative=official_nn)
if outcome['next_week']['rounds_left']:
    following = chip_strategy(next_market, **outcome['next_week'])
~~~

Week contains drivers and constructors with code, points and price in millions. Supply seven held codes or a fresh draft with played=0, current=[] and bank=0. The draft budget is $100m. Rounds left includes this round. Free transfers are the remaining 0–3 available at comparison. Transfers already made are outside the calculation. Unused allowance rolls over to a maximum of one extra transfer, with no carry after a draft, Wildcard or Limitless. The local assumption for Wildcard carry still requires platform confirmation.

Every option searches legal five-driver and two-constructor lineups. Gain compares the optimised net points with the optimised no-chip lineup after fees of ten points per excess transfer. It is separate from gain against the held lineup or a longer-horizon planner. The recommendation maximises positive gain after the existing reserve for future chip use. The reserve fades over the last seven rounds. This is a heuristic, with no claim to optimal season timing.

| Chip | Effect and required inputs |
|---|---|
| Wildcard | Waive transfer costs within budget and retain the new team. Available after one played round. |
| Limitless | Remove both budget and fee constraints for this round, then restore original team and bank. Available after one played round. |
| Triple Boost | Apply 3× and 2× to distinct projected drivers and score those locked assignments. |
| Autopilot | Apply 2× to the highest actual scoring owned driver. Requires aligned draws with all driver means matching within 0.05 points. |
| No Negative | Use expected scores after flooring each category separately. Settlement requires supplied category-floored totals, including constructors. A simple floor on the weekend total is insufficient. |
| Final Fix | Evaluate separately after qualifying using the remaining forecast only. |

For large runs Autopilot keeps full forecast means and estimates the incremental bonus over the best fixed boost with up to 1,024 shared simulation IDs. Larger samples use NumPy generator seed 42 without replacement. This bounds latency and preserves driver correlations. Sampling uncertainty can change close rankings. The report exposes autopilot_draws. Missing evidence leaves the affected chips unavailable.

## Final Fix

~~~python
from src.fantasy_chip_strategy import final_fix_strategy

proposal = final_fix_strategy(
    report, driver_prices, remaining_driver_forecasts,
    qualifying_end=q_end, forecast_at=forecast_time,
    as_of=decision_time, race_start=gp_start,
    locked_chip=None,
)
result = settle(report, None, full_weekend_scores,
                fix=proposal, remaining_actual=post_swap_scores)
~~~

Use this path only when the report's no-chip baseline was locked. Pass timezone-aware timestamps supported by session evidence. The engine checks ordering, inventory, driver identities and affordability. It assumes supplied timestamps, scores and prices are trustworthy. Use a complete driver-only forecast and the actual points earned after the swap for both affected drivers. A boosted outgoing driver's multiplier passes to the replacement only on remaining points. The swap expires and next week's bank and roster derive from the locked team. No other chip can be combined with it.

## Validation

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_fantasy_chip_strategy.py tests/test_fantasy_season_policy.py
~~~

Tests cover chip effects, eligibility, inventory, settlement, post-Q timing, zero to three available transfers and the bounded Autopilot estimate. These are deterministic scenarios, not evidence of a realised season advantage.
