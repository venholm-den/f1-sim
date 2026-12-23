# Direct pre-lock Fantasy projections

Test this candidate prospectively on standard weekends. Preserve Sprint Keep. The direct model improved errors for both asset types, but its incremental transfer benefit over combined remains uncertain.

## Timed sample

| Format | Model | Driver MAE | Constructor MAE | Draft points | Free vs Keep | Paid allowed vs Keep |
|---|---|---:|---:|---:|---:|---:|
| Standard (35) | Control | 11.01 | 17.38 | 149.43 | −9.06 | −8.11 |
| Standard | Combined | 10.74 | 17.14 | 161.83 | +1.80 | +6.11 |
| Standard | Direct | 9.53 | 15.85 | 171.17 | +9.63 | +15.46 |
| Sprint (12) | Control | 13.51 | 19.71 | 185.50 | −11.75 | −14.75 |
| Sprint | Combined | 13.15 | 18.76 | 168.17 | −8.25 | −9.17 |
| Sprint | Direct | 11.66 | 17.20 | 195.25 | −11.25 | −4.00 |

Standard paid-allowed gains versus Keep were +13.13, +12.07 and +32.60 in 2024–26 respectively. The approximate 95% interval was +3.86 to +28.49 overall, versus −6.77 to +26.20 when compared with combined. For Sprint weekends, the corresponding intervals were −24.59 to +18 and −17.25 to +26. These intervals resample 10,000 paired weekend means using NumPy default_rng(20261217), in order Sprint then standard, Keep then combined. Historical dependence and multiple inspected experiments limit inference.

## Method

- Read [joint forecasts](joint-replay.md) from 60 pre-lock checkpoints. Optimise once per model on pooled means, unlike averaging three separately optimised scores. Use the same synthetic held roster, rules and market across arms, scoring after transfer penalties and boosts. Average absolute asset errors within each weekend before averaging weekends.
- Learn four targets directly from reconciled Fantasy Tools scoring categories. Sum race and Sprint overtake points and signed places separately, constructor qualifying teamwork and pit bonuses together, and remaining points as the residual. Fit drivers and constructors separately. A constructor uses its own archived categories. No target-week score is used to select a lineup.
- Use the two simulator projections, price, Sprint indicator and interaction with combined, past six observations of each category by asset code and historical field-average passing points at the same named event. Earlier scores start in 2023. Code and event name changes can reduce history coverage. Each round updates the historical library only after the forecasts.
- Refit ridge regression (penalty 10 on all scaled coefficients) on earlier forecast origins only, sharing data across formats but keeping 13 stage-only origins separate from timed training. Floor negative expected overtake points at zero. Sum component estimates and shrink toward combined with eight pseudo-weekends. The first forecast falls back to combined. Category columns in assets.csv are before shrinkage. These choices are exploratory.
- Timing uses the same proxy deadline and practice timestamps as the [combined study](combined-fantasy.md). Prices, asset activity and score availability are reconstructed, including potential subsequent corrections. No fresh validation or live changes.

## Reproduction

From the main checkout use a new destination.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.direct_fantasy outputs/direct_fantasy/new-study
.\.venv\Scripts\python.exe -m pytest -q tests/test_direct_fantasy.py
~~~

[Forecasts](../outputs/direct_fantasy/r1/forecasts.json) · [Asset scores](../outputs/direct_fantasy/r1/assets.csv) · [Lineups](../outputs/direct_fantasy/r1/decisions.csv) · [Summary](../outputs/direct_fantasy/r1/summary.csv) · [Protocol](../outputs/direct_fantasy/r1/protocol.json)


## Carrying decisions forward

The [rolling replay](../outputs/direct_fantasy/r1/rolling/annual.csv) compared six paths on identical starting rosters, from round four in each season. Over 62 rounds, 44 had verified timing against a reconstructed deadline. All paths used the same historical form method on the other 18. Each policy could use Triple Boost once per season. Future rounds used estimated prices and form only. Each step carried over its own holdings, cash and free transfers.

| Season | Control 1 | Combined 1 | Direct 1 | Control 3 | Combined 3 | Direct 3 |
|---|---:|---:|---:|---:|---:|---:|
| 2024 | 3,641 | 3,428 | 3,542 | 3,714 | 3,452 | 3,541 |
| 2025 | 3,220 | 3,804 | 3,906 | 3,805 | 3,643 | 4,333 |
| 2026 | 3,454 | 3,716 | 3,685 | 3,676 | 3,819 | 3,931 |
| Total | 10,315 | 10,948 | 11,133 | 11,195 | 10,914 | 11,805 |

The three-round direct model beat three-round control by 610 and combined by 891. It trailed control by 173 in 2024. Adding direct paths changed the shared reset dates because every policy restarts when any held asset disappears. Ten starts include three opening drafts. Compare within this table only. The results do not include the full-calendar chip experiment and cannot be added to it.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.joint_replay outputs/direct_fantasy/r1 outputs/direct_fantasy/r1/new-rolling --direct
~~~
