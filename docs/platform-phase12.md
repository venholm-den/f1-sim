# Phase 12 • Fantasy strategy evaluation

**Keep the recent-error strategy and chip calendar.** None of 14 strategies exceeded 6,200. The best minimum was 6,101, leaving 100 points to reach 6,201. The highest individual path scored 6,141. These historical results do not establish what was playable at lock. Only six of 23 weekends in 2026 had timed hybrid forecasts.

[Interactive dashboard](../outputs/phase12/comparison/dashboard.html) · [All scores](../outputs/phase12/comparison/leaderboard.csv) · [Decisions](../outputs/phase12/comparison/verified.csv)

## Decision attribution

On each of the 71 weekends, both strategies started with the control's holdings, cash, free transfers, boost and chips. The [reset experiment](../outputs/phase12/attribution/README.md) audited each alternative against the prior control path, then discarded its state. It assigns changes induced by chip use to the chip, including any roster or fee changes.

| Season | Ordinary roster | Ordinary boost | Ordinary fees | Chip effects | Final Fix | Total difference |
|---|---:|---:|---:|---:|---:|---:|
| 2024 | +26 | +31 | 0 | −57 | −96 | −96 |
| 2025 | +58 | −13 | 0 | −91 | 0 | −46 |
| 2026 | −18 | +20 | 0 | +274 | 0 | +276 |

The apparent 2026 gain assumes repeated access to Triple Boost on six weekends. It cannot be added to a season score. Only two points came from ordinary decisions.

In a subsequent continuous experiment we discounted future Triple Boost gains by 5% per weekend on timed forecasts. At original prices the strategy switched from Abu Dhabi to the United States. The United States gained 124 points. Mexico lost 38, São Paulo gained four, Las Vegas lost 59, Qatar lost 41 and Abu Dhabi lost 66. The strategy finished 76 behind. Later changes to the roster and other chips contribute to this gap.

## Driver calibration

The [expanding regression](../outputs/phase12/calibration/README.md) learned from 1,465 driver records. Fit each weekend using prior residuals alone. Combined driver MAE fell from 10.2694 to 10.2317 points, a 0.37% reduction. The constrained fit gave retirement risk zero weight throughout 2025 and 2026. The 2026 practice coefficient reached its ceiling. This particular risk adjustment failed to add Fantasy value even though it improved the retirement probability forecast in Phase 11.

## Multi-week decisions

Every policy used three inactive-asset sale prices over 24, 24 and 23 chronological weekends. The 2026 shared-roster replay also excludes the disputed driver at round 19. Rank by exceeding 6,200 in all six 2026 cases with no loss to recent error at any earlier season price, then by 2026 minimum and lowest three-year total under a common price. The audit checked 3,948 decisions after removing duplicate controls. The five tied alternatives below produced the same roster sets, boost, triple, chip and Final Fix scores as the control throughout the ledger.

| Strategy | 2026 minimum | Lowest three-year total | Protected 2024–25 |
|---|---:|---:|---|
| Recent error | 6,101 | 16,855 | Yes |
| Damped drift, Claude, Qwen, rolling prices, Triple Boost shrinkage | 6,101 | 16,855 | Yes |
| Rolling with calibration | 6,101 | 16,554 | No |
| Calibrated drivers | 6,074 | 16,554 | No |
| Triple Boost discount | 6,025 | 16,358 | No |
| Triple Boost priority | 6,025 | 16,089 | No |
| Rolling flat prices | 5,961 | 16,769 | Yes |
| Downside only | 5,724 | 16,245 | No |
| Price growth | 5,723 | 16,182 | No |
| Growth and calibration | 5,690 | 16,190 | No |

- Price overlays use at least three of five earlier same-season price changes and up to four future weekends. Claude contributed a cumulative drift term. Qwen supplied a median and dispersion adjustment scaled by price. Both preserve the existing points and transfer rules.
- The rolling planner searches up to three ordinary fallback weekends and stops before a planned chip. It carries prices, cash and transfer allowances through the search, then executes only the first action. Future points use present form with a sprint adjustment. The existing timed planner stays in place.
- After the attribution study, three exploratory variants reconsidered Triple Boost on free timed weekends using discounting, previous timed coverage or shrinkage toward today's gain. Every continuous replay enforced single use.

## Reproduction and limits

Base 0a5bd9cde8b692b213fa4715ed72cabecb0445d5 plus the local Phase 11 working tree. Claude provided [a design](../outputs/phase12/claude.md). Three local models handled [11 design, test and review tasks](../outputs/phase12/reviews.csv). Three Codex workers completed attribution, calibration and dashboard work after a quota interruption. The [dashboard check](../outputs/phase12/acceptance.log) reconciled 168 paths at both 390 and 1440 pixels.

Use the main checkout and original pinned archives. The replay commands create new directories. Preserve existing runs and use an isolated output tree for reproduction.

~~~powershell
$python = '.\.venv\Scripts\python.exe'
& $python -m scripts.p12_calibration
& $python -m scripts.p12_attribution
& $python -m scripts.p12_fantasy outputs/phase12/r1
& $python -m scripts.p12_rolling outputs/phase12/rolling
& $python -m scripts.p12_chips outputs/phase12/chips
& $python -m scripts.p12_publish
& $python -m pytest -q (Get-ChildItem tests/test_p12*.py).FullName
~~~

The [full regression run](../outputs/phase12/regression.txt) recorded 1,531 passes, four skips and seven warnings. All 12 focused Phase 12 tests passed.

No scheduler, live parameters or frozen forecasts changed. Repeated use of the same seasons limits generalisation. Next, evaluate the expected benefit of spending a chip now against holding it from the same starting team through the season end. Keep later decisions legal and separate exploratory replays from fresh prospective evidence.
