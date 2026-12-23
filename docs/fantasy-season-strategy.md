# Fantasy season strategy: budget building and chip timing

Retrospective study for the 2027 tool-run team. It asks three things: which strategy works over a season, when price rises (budget building) matter most, and how chip timing compares with a no-chip control. Nothing here changes a live default.

## Short answer

- **Chase points, not prices.** A points-only team grew its value by about $30m a season anyway (to $128m–$136m), because the assets that score are the ones that rise. Folding projected price rises into the objective never beat points-only by more than the replay's own noise, and strong weighting cost 200–600 points over four seasons.
- **Cash matters most early, but only because more races are left.** An extra $1m bought about 1.7 points per race at every stage of the season. So $1m gained by round 2 is worth about 35–40 points by the end, round 12 about 20, and the last five rounds almost nothing. Use price rises as a tie-break in the first half at most, and ignore them in the last third.
- **Chips, against no chip** (average gain per season, 2023–26): Limitless about +70 at a random round and about +87 in the first third; Triple Boost about +47 whenever; No Negative about +17, or +24 on Sprint weekends; Autopilot about +3. A one-week Wildcard rebuild did not help (about −40 on average, inside the noise). It needs a multi-week plan to be worth anything.

## Data

The Fantasy Tools archive in `data/fantasy_market/weekly_history.csv` (captured 10 Oct and 8 Dec 2026) holds a price and score for every asset at every round:

| Season | Rounds | Sprints | Asset rows | Price + change = next price |
|---|---:|---:|---:|---:|
| 2023 | 22 | 6 | 682 | 650/650 |
| 2024 | 24 | 6 | 759 | 720/724 |
| 2025 | 24 | 6 | 782 | 749/749 |
| 2026 | 23 | 6 | 792 | 754/755 |

Gaps: nothing before 2023 (the source starts there). The official game's own quotes were captured only for 2026 rounds 16–23. There, prices match Fantasy Tools apart from one code clash. All earlier prices are reconstructions published after the season, so they are not proof of what was shown at lock. Round prices are pre-race prices, so they are fair to use at each lock. There is no record of Final Fix windows or of the official per-category No Negative floors.

## Method

`scripts/fantasy_season_strategy.py` replays a synthetic team for each season from a $100m round-one draft. It uses the season policy optimiser (`src/fantasy_season_policy.py`), with two free transfers, one carried, 10 points per extra transfer and the 2× boost on the top projected driver. The projection is the horizon replay's form estimate: price prior, the last three rounds and the same event last year, plus a Sprint term. Price rises come from the walk-forward ridge model in `src/fantasy_prices.py`. Each lock sees only that round's quote and earlier results.

- **Budget arms** add `k × rounds left × projected rise ($m)` to each asset's points when choosing the team. Boosts still follow points alone. Phases: all season, first third, first half, second half. k is 0.1–2. For scale, the measured value of $1m is about 1.7 points per race.
- **Value of cash:** at every lock, the best projected fresh team is compared at budgets of B and B+$2m (B = $100m and $105m), then scored on actual points.
- **Chips:** each chip is played at every eligible round from the no-chip path's held team, and settled on actual points. Wildcard is scored to season end, because it changes the team. The others are one-week effects. No Negative floors the qualifying, Sprint and race totals separately. That is cruder than the game's per-category floor. Final Fix is not modelled.
- **Noise floor:** the points-only path was rerun with ±0.5-point random jitter on projections (5 seeds plus the original). Season totals moved with a standard deviation of 70–250. Over four seasons, any arm's difference from points-only had a standard deviation of about 300.

## Results

### Budget building

Four-season total against points-only (20,292). Original run, then the mean over 6 jittered reruns:

| Arm | k | Original | Rerun mean | Rerun range |
|---|---:|---:|---:|---|
| All season | 0.1 | — | +84 | −181 to +737 |
| All season | 0.5 | −17 | +62 | −201 to +690 |
| All season | 1 | −197 | — | — |
| All season | 2 | −413 | — | — |
| First half | 0.1 | — | +18 | −179 to +350 |
| First half | 0.5 | +170 | +156 | −215 to +629 |
| First half | 1 | −616 | — | — |
| First third | 0.5 | −316 | — | — |
| First third | 1 | −388 | — | — |
| Second half | 0.5 | −133 | — | — |
| Second half | 1 | −187 | — | — |

A small first-half weight (k 0.5) was the best arm. Half of its season reruns still lost to points-only, and 2025 went against it. Treat it as a candidate tie-break, not a rule. Final team value moved by at most $2m between arms (about $130m average), so pricing in rises buys very little extra cash. Points-only paid 30–40 points of transfer fees a season.

Price moves are a similar size all season (mean absolute change $0.30m in the first third, $0.33m later). The best seven rises in a round add up to about $3.3m early and $4.3m later.

### Chips

Realised gain against the no-chip path, averaged over 2023–26 (points per season):

| Chip | Random round | First third | Middle | Last third | Sprint | First eligible | Best in hindsight |
|---|---:|---:|---:|---:|---:|---:|---:|
| Limitless | +68 | +87 | +63 | +58 | +64 | +97 | +149 |
| Triple Boost | +47 | +47 | +45 | +50 | +47 | +52 | +107 |
| No Negative | +17 | +17 | +13 | +21 | +24 | +22 | +56 |
| Autopilot | +3 | +4 | +2 | +4 | +3 | +8 | +41 |
| Wildcard (to season end) | −40 | −81 | −42 | 0 | −55 | −71 | +75 |

- **Limitless** is worth most early, while your own budget is furthest below the field's best team. Its projected gain tracked the realised gain (correlation 0.45). The existing reserve rule (play once projected gain beats 25) fired at the first eligible round in every season, which was +97 on average but only +24 in 2026.
- **Triple Boost** timing hardly mattered on average (correlation 0.26 between projected and realised gain). Pick a week where one driver's projection clearly stands out.
- **No Negative** paid most on Sprint weekends, where there are more sessions to lose points in.
- **Autopilot** is small with a fixed lineup. Use it any time.
- **Wildcard**: the one-week rebuild found only about 5 projected points, because the weekly policy already makes two or three transfers. Rebuilding then nudged the path away from rising assets: final team value was up to $7m lower in 2025. The season effect is mostly path noise (about ±250 a season). A Wildcard needs a multi-week objective, such as a run of similar circuits or a pecking-order change, before it should be spent.

Rough season calendar from these numbers: Limitless in the first third, No Negative on a Sprint, Triple Boost when one driver stands out, Autopilot any time. Together that is worth roughly +150 to +180 a season over no chips. Hold the Wildcard for a planned rebuild.

## Limits

These are synthetic teams drafted at round one, with a simple form projection, not the app's simulator or a real held team. Four seasons are few, and each replay path is chaotic: a half-point change in one projection can move a season by hundreds of points. Chip gains are one chip at a time against one base path, so combinations and inventory interactions are not tested. Results were inspected while writing this, so a fresh 2027 shadow run is the real test.

## Reproduce

Choose a new output folder. The run takes about 8 minutes on one core.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.fantasy_season_strategy data\fantasy_market\weekly_history.csv outputs\season_strategy\new-run
~~~

It writes `coverage.csv`, `price_moves.csv`, `cash_value.csv`, `budget_arms.csv`, `chip_rounds.csv`, `chip_rules.csv` and `paths.json`.
