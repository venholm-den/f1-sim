# Phase 4B | Decision-focused prediction: better metrics did not mean more points

[Follow-up review of official chip rules and inactive sale prices](phase4/valuation-review.md)

[Pre-registration and addenda](../outputs/phase4b/plan.md) · [Leaderboard](../outputs/phase4b/r1/leaderboard.csv) · [Prediction metrics](../outputs/phase4b/r1/metrics/prediction_summary.csv) · [Same-state split](../outputs/phase4b/same-state/chip_split.txt) · [Chip-locked follow-up](../outputs/phase4b/locked/leaderboard.csv) · [Independent audit](../outputs/phase4b/independent/report.md) · [Harness](../scripts/p4b_decision.py)

No challenger beat the 5,711 benchmark under the pre-registered rule. `ridge_rank` scored **5,885** in 2026 (+174, above the 5,800 stretch target), but it lost 92 points in 2024 and 194 in 2025. It fails the candidate rule, and nearly all of its gain came from chip timing rather than better lineups. Every other projection, boost or transfer rule tied or lost. The benchmark stays at 5,711, nothing was promoted, and the forecast task stayed **Disabled**.

## Design

Every arm starts from the 5,711 `local_yield` path and changes decisions only on post-opening untimed weekends: 16 in 2026, 3 in 2025 and 2 in 2024. Opening and timed weekends are shared, so earlier seasons differ mainly through carried team state. The constants were fixed before any score was seen: downside 0.5, N_EFF 3, transfer margin 5 and team blend 0.5.

## Full-path results (net points)

| Arm | Idea | 2024 | 2025 | 2026 | Δ vs 5,711 (2026) | 2026 round-bootstrap 95% CI |
|---|---|---:|---:|---:|---:|---|
| ridge_rank | ridge ordering, form magnitudes | 4,982 | 5,471 | **5,885** | +174 | −152 to +554 |
| **local_yield** | control | 5,074 | 5,665 | **5,711** | 0 | — |
| transfer_margin | ≥5 pts per paid transfer | 5,074 | 5,665 | 5,711 | 0 (never fired) | — |
| boost_q25 | boost on 25th-percentile outcome | 5,074 | 5,665 | 5,695 | −16 | −48 to 0 |
| ridge | Phase 3 ridge on the new base | 5,074 | 5,471 | 5,626 | −85 | −418 to +217 |
| boost_median | boost on median outcome | 5,074 | 5,665 | 5,620 | −91 | −288 to +66 |
| eb_shrink | noise-weighted shrink to median | 5,091 | 5,343 | 5,589 | −122 | −596 to +346 |
| risk_combo | downside + team_sum + margin | 5,074 | 5,567 | 5,553 | −158 | −592 to +269 |
| downside | minus 0.5 × downside semideviation | 5,074 | 5,728 | 5,392 | −319 | −643 to +19 |
| team_sum | constructor from its drivers | 5,074 | 5,519 | 5,384 | −327 | −758 to +152 |
| transfer_gate (Qwen4) | swap only if gain > noise SE | 5,074 | 5,758 | 5,226 | −485 | −782 to −197 |
| null_hold | no voluntary transfers | 5,111 | 5,501 | 5,008 | −703 | −993 to −421 |
| null_permute ×3 | projections shuffled | 4,803–4,977 | 4,649–4,873 | 2,969–3,190 | about −2,600 | — |

The bootstrap resamples rounds as if they were independent, which ignores path dependence, so treat the intervals as approximate. See the [bootstrap output](../outputs/phase4b/bootstrap.txt).

## Prediction accuracy (21 untimed weekends, 2024–26)

| Arm | Driver MAE | Driver Spearman | Driver top-5 | Close-pair order | Constructor MAE | Lineup regret |
|---|---:|---:|---:|---:|---:|---:|
| ridge | **10.72** | 0.596 | 0.648 | 0.583 | **17.05** | 91.4 |
| ridge_rank | 11.04 | 0.596 | 0.648 | 0.583 | 17.56 | **84.5** |
| local_yield (form) | 11.20 | 0.582 | 0.638 | 0.585 | 17.58 | 93.1 |
| eb_shrink | 11.26 | 0.570 | 0.648 | 0.575 | 18.64 | 102.6 |
| downside | 12.18 | 0.562 | 0.667 | 0.565 | 19.54 | 96.1 |
| team_sum | 11.20 | 0.582 | 0.638 | 0.585 | 17.32 | 86.9 |
| null_permute (mean) | 17.46 | −0.05 | 0.22 | 0.47 | 33.06 | 206.3 |

Lineup regret is the hindsight-optimal 5+2 score minus the actual score of the team each projection would pick unconstrained, at the control's budget that weekend.

- **MAE is the wrong target.** Ridge has the best MAE and lost 85 points.
- **Ordering versus magnitude.** ridge_rank keeps ridge's ordering but form's point spread. It had the best regret and the best 2026 path. Magnitudes matter because the optimiser trades points against price across assets.
- **Regret does not predict path points.** team_sum had the second-best regret yet lost 327 points. Carried state, transfers and chip timing dominate single-weekend accuracy.
- **Close-pair order and top-5 hits barely separate the real projections** (0.565–0.585), so weekly ranking at the selection boundary is near the noise floor.

## Why the paths moved: chips

The independent audit found that +134 of ridge_rank's +174 came from weekends where chip use differed. Round 4 is the clearest case: Limitless was played a week earlier (+116 in round 4, −35 in round 5). The pre-registration's wording, "chips stay with the existing calendar", was inaccurate. The calendar code is unchanged, but it runs on each arm's projection, as in Phase 3. This is disclosed as a protocol deviation.

**Same-state evaluation** (measurement addendum prompted by Qwen4): each arm decided each weekend from the control's exact state, scored for that weekend only.

| Arm | Lineup-only Δ (chip matched) | Weekends | Δ where chip differed | Weekends |
|---|---:|---:|---:|---:|
| team_sum | +74 | 6 | −78 | 2 |
| ridge | +42 | 8 | −46 | 2 |
| eb_shrink | +42 | 9 | −336 | 7 |
| boost_median | +28 | 1 | 0 | 0 |
| ridge_rank | **+6** | 7 | +221 | 3 |
| downside | −16 | 7 | −261 | 5 |
| transfer_gate | −91 | 9 | 0 | 0 |
| null_hold | −173 | 14 | 0 | 0 |

ridge_rank's lineup decisions were worth +6 over 7 weekends. Its advantage was chip timing, and a one-weekend score also omits the future value of a spent chip.

**Chip-locked follow-up** (registered after r1, exploratory): each arm chose its lineup but took its chip from the control projection's calendar for its own state.

| Arm | 2024 | 2025 | 2026 |
|---|---:|---:|---:|
| lock_downside | 5,074 | 5,728 | 5,590 |
| lock_ridge | 5,074 | 5,522 | 5,528 |
| lock_team_sum | 5,074 | 5,519 | 5,528 |
| lock_ridge_rank | 5,073 | 5,522 | 5,526 |
| lock_eb_shrink | 5,091 | 5,544 | 5,315 |
| lock_null_permute1 | 4,762 | 5,152 | 3,096 |

All locked arms lost to 5,711, and locked ridge_rank lost 185. Small single-weekend lineup gains did not survive a full path. Once the team differs, the calendar also differs for that state: for example, lock_team_sum skipped the Japan Wildcard. Chip effects therefore cannot be removed from a path replay by locking alone.

## Boost, transfers, downside and correlation

- **Boost.** Expected-value boosting (the existing rule) was best. The 25th-percentile and median rules each changed one weekend and lost 16 and 91 points respectively.
- **Transfers.** The control never made a paid transfer on these weekends, so the margin rule was vacuous. Restricting transfers was costly: transfer_gate lost 485 and holding the team lost 703. The optimiser's free transfers are valuable, and noise-based hesitation discarded them.
- **Downside risk.** The downside penalty worsened MAE and ranking and lost 319 points.
- **Uncertainty.** eb_shrink lost 122 points, and its same-state lineup gain (+42) was outweighed by chip side effects.
- **Constructor correlation.** team_sum improved constructor MAE (17.32 against 17.58) and regret, then lost 327 points on the path. Qwen4's joint driver-plus-constructor reward was not implemented, because it needs a pairwise optimiser.

## Verification

- **Control reproduced.** local_yield matched the Phase 3 path row for row; the harness aborts otherwise.
- **Determinism.** A no-cache rerun matched all 1,136 decision rows.
- **2026 audit.** The pinned `scripts.audit_fantasy_2026` confirmed 5,885, 5,711, 5,711, 5,695 and 5,626. The independent Claude scorer (standard library only) matched ridge_rank, local_yield, transfer_margin, boost_q25 and transfer_gate exactly, with 0 point discrepancies in 115 rows.
- **Known audit caveats.** There is a 0.6m budget understatement at R12 and R20 from inactive held drivers, which is conservative. The official 2026 FAQ confirms both multipliers apply to separate drivers.
- **Leakage.** The poison test replaced all 2026 outcomes from rounds 4, 11 and 16 onwards with garbage. The local_yield and ridge_rank decisions stayed byte-identical. The metrics code was rechecked on 48 rows.
- **Tests.** The full suite passed 1,391 tests with 4 skips and 7 warnings, including the 5 new tests in `tests/test_p4b_decision.py`. See the [regression log](../outputs/phase4b/regression.txt).

## Local models and agents

| Job | Model | Use | Decision |
|---|---|---|---|
| ca974369480a | Qwen4 35B | Rule design | Accepted the transfer gate and the regret metric; the joint reward was not implemented |
| 965d69ce9715 | Gemma 4 E4B | Risks | Generic; nothing applied |
| 97903e70a324 | Qwen4 35B | Code review | Rejected all three claims after checking the engine |
| d0c54404ab3b | Qwen4 35B | Results critique | Accepted: one overclaim corrected and the same-state evaluation added |
| Claude subagent | Opus | Independent audit, poison test, metric check | Totals confirmed; protocol deviation found |

## Unsuccessful experiments, all recorded

ridge, eb_shrink, downside, team_sum, risk_combo, boost_median, boost_q25, transfer_margin (vacuous), transfer_gate and all five chip-locked arms lost to or tied 5,711. ridge_rank won 2026 but failed 2024 and 2025.

## Next decision

Keep local_yield (5,711) as the benchmark. Decision quality on these weekends is dominated by chip timing, not lineup prediction. The next useful work is to pre-register a prospective test of ridge ordering against form, with chip choices evaluated over the remaining season rather than one weekend, at the next season opener. A season-level chip-value model would also help. Do not retune on 2024–26.

## Reproduce

~~~powershell
$python = '.\.venv\Scripts\python.exe'
& $python -m scripts.p4b_decision outputs/phase4b/check-r1
& $python -m scripts.p4b_metrics outputs/phase4b/check-r1/replay.json outputs/phase4b/check-r1/metrics
& $python -m scripts.p4b_decision outputs/phase4b/check-same --same-state outputs/phase4b/check-r1/replay.json
& $python -m scripts.p4b_decision outputs/phase4b/check-locked --set locked
& $python -m pytest -q
~~~

Each screen takes about 15–20 minutes with three workers. r1's `protocol.json` hash predates the later additions of the same-state mode and the locked set. The clean r2 rerun reproduced r1's decisions exactly.
