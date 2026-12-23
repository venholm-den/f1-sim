# Phase 11 • Retirement, practice pace and Fantasy decisions

Research only on 0a5bd9cde8b692b213fa4715ed72cabecb0445d5 plus local Phase 10 work. No deployment or automation changes.

## Retirement evaluation

The [matched comparison](../outputs/phase11/retirement/README.md) uses 43 verified simulator snapshots, grouped into 35 weekend-stage observations. No 2024–25 prospective snapshots qualified. The same weekend can occur at several stages. Never add those counts. Each weekend gets equal weight. Lower Brier scores are better.

| Stage | Weekends | Simulator | Challenger |
|---|---:|---:|---:|
| PRE | 8 | 0.13981 | 0.12208 |
| FP1 | 5 | 0.14658 | 0.12949 |
| FP2 | 6 | 0.12753 | 0.11557 |
| FP3 | 6 | 0.12687 | 0.11446 |
| SQ | 1 | 0.16707 | 0.13723 |
| Q, after lock | 8 | 0.13249 | 0.11859 |
| Sprint, after lock | 1 | 0.16692 | 0.13723 |
| Latest before lock | 9 | 0.13675 | 0.12069 |

The last available forecast before the historical lock proxy had 196 matched driver outcomes. The challenger won eight weekends. A five-weekend field-rate forecast scored 0.12718. Scoring only the seven weekends with historical library labels gave 0.12765 versus 0.11532. The other two used completed score jobs for Mexico and Abu Dhabi solely for evaluation. The challenger excludes historical races started less than 24 hours before each snapshot cutoff. Historical roster and correction availability are uncertain.

The [attribution](../outputs/phase11/retirement/attribution.csv) replaces each forecast with its matched weekend mean, then compares these flat forecasts. Of the 0.01606 gain, 0.01000 came from the field mean and 0.00606 from variation between drivers. This decomposition is descriptive. Dropping each weekend in turn left the total gain between 0.01253 and 0.02007. Several simulator versions contribute, and the sample remains small.

## Pace

[Historical practice study](../outputs/phase11/pace/README.md) across 71 weekends. Same positive numeric classifications and equal weekend weighting as Phase 10. Lower mean absolute error in positions is better.

| Model | Qualifying | Classified finish |
|---|---:|---:|
| Phase 10 | 2.895 | 2.826 |
| Circuit history | 2.901 | 2.857 |
| Teammate differences | 2.852 | 2.820 |
| FP3 rank at 30% | 2.744 | 2.740 |
| FP2 to FP3 progression | 2.762 | 2.754 |

The FP3 blend led in both columns. Only 40 weekends had paired usable practice sessions, five in 2026. Missing signals retain the Phase 10 forecast. The reconstructed schedule, laps and clean-lap flags do not establish live availability.

## Fantasy evaluation

The control is the Phase 9 recent-error selector. Each strategy is ranked by passing all gates, then minimum 2026 score over six price and roster paths, then lowest three-year sum across prices using original rosters. Require 6,200 or more on all six plus no loss to the control in 2024 or 2025 under each price. A placebo cannot qualify for adoption.

Claude proposed reweighting the race component for excess retirement risk. The implementation estimates exposure using a driver's last five weekends of race points less the DNF penalty, floored at zero, with zero race points assumed for newcomers. Multiply exposure by (field mean risk − driver risk) / (1 − field mean risk). This approximates an embedded average retirement rate. Qwen's downside-only variant caps positive adjustments at zero. Placebo rotates risk by one alphabetically sorted driver. Practice uses one utility point per expected finish place gained by the FP3 blend. Combined adds practice and retirement adjustments.

Only current-week driver utilities in the main forecast change. Constructor projections, alternative timed paths, future forecasts and game rules stay fixed. The optimizer reconsiders transfers, boosts and chip opportunities. Actual scoring uses the unchanged results. Six of 23 weekends in 2026 have timed hybrid evidence. All 2026 outcomes have been used in earlier research. This replay is retrospective.

## Results and decision

Keep the recent-error selector and chip calendar. None passed 6,200. The [independent audit](../outputs/phase11/r1/leaderboard.csv) checked 1,692 decisions including 282 control rows exactly matching the pinned [Phase 9 ledger](../outputs/phase9/r2/verified.csv). The [weekend ledger](../outputs/phase11/r1/verified.csv) records scores, chips, budgets and teams.

| Strategy | 2024 floor | 2025 floor | 2026 floor | 2026 shared roster floor |
|---|---:|---:|---:|---:|
| Recent error | 5,020 | 5,734 | 6,101 | 6,141 |
| Practice | 4,902 | 5,292 | 6,101 | 6,074 |
| Excess risk | 4,395 | 5,332 | 5,802 | 5,802 |
| Combined | 5,220 | 5,109 | 5,516 | 5,514 |
| Risk | 4,940 | 5,276 | 5,476 | 5,514 |
| Placebo | 4,729 | 5,356 | 5,137 | 5,137 |

At original prices in 2026, practice alone preserved all 23 lineups. Combined changed every lineup and four chip dates. It gained 24 points through round two but finished 585 behind. The largest loss was 87 at Abu Dhabi. This is a path-dependent comparison. It cannot attribute the deficit to individual transfers.

Next, compare forecast utility against realised Fantasy points on the same starting roster each weekend. Separate transfer, boost and chip choices before allowing the rolling squad to diverge. Keep the retirement and FP3 candidates in research pending fresh timestamped trials.

The full regression run recorded 1,517 passes, four skips and seven warnings. The final focused run passed 19 Phase 11 tests, including two additional attribution and coverage checks.

## Reproduction

Use the main checkout, Phase 9 archives and both app workspaces. Run the replay into a new directory and audit the same directory.

~~~powershell
$python = '.\.venv\Scripts\python.exe'
& $python -m scripts.p11_retirement
& $python -m scripts.p11_diagnostics
& $python -m scripts.p11_pace
& $python -m scripts.p11_fantasy outputs/phase11/repeat
& $python -m scripts.p11_audit outputs/phase11/repeat
& $python -m pytest -q (Get-ChildItem tests/test_p11*.py).FullName
~~~

The replay adds optional policy and adjustment arguments to scripts/phase9.py. The older Phase 9 report checks the exact historical script hash. For that specific reproduction use [the verified original](../outputs/phase11/phase9-original.py) in an isolated copy. The original ledgers and frozen manifests remain unchanged.

Three Codex workers implemented the simulator comparison, pace study and independent audit. [Claude's design](../outputs/phase11/claude.md) and [ten local tasks](../outputs/phase11/reviews.csv) supplied ideas, test cases and review. No model output was accepted as measured evidence.
