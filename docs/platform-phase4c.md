# Phase 4C | Chip planner: no improvement, and Final Fix was correctly unused

[Follow-up review of official chip rules and inactive sale prices](phase4/valuation-review.md)

[Pre-registration](../outputs/phase4c/plan.md) · [Leaderboard](../outputs/phase4c/r1/leaderboard.csv) · [Final Fix log](../outputs/phase4c/r1/fixlog.json) · [Final Fix on the 5,711 path](../outputs/phase4c/r1/fix-local_yield.txt) · [Hindsight ceiling](../outputs/phase4c/fix-ceiling.txt) · [Chip timing](../outputs/phase4c/chip-timing.txt) · [Independent audit](../outputs/phase4c/independent/report.md) · [Harness](../scripts/p4c_chips.py)

No chip-planner change beat either base, and the 5,800 target was not reached. The benchmark stays at **5,711** (`local_yield`). The `ridge_rank` base reproduced its 5,885 but still fails 2024–25. The forecast task stayed **Disabled** and nothing was promoted.

## Final Fix on the 5,711 path: were opportunities available at the deadline?

Every post-qualifying assessment was logged with its inputs: prices, that weekend's qualifying points, earlier rounds and the published timetable. Hindsight race points were used only afterwards, to evaluate the proposals.

| Season | Legal weekends | Inside timing gate | Swap proposed | Best expected gain | Threshold | Fired | Hindsight of proposals > 5 | All proposals |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2024 | 7 | 7 | 7 | 17.4 | 17 | R9 | +98 (4) | +120 |
| 2025 | 19 | 19 | 18 | 9.2 | 17 | — | +36 (7) | +38 |
| **2026** | **17** | **17** | **15** | **9.6** | **17** | **—** | **−70 (2)** | **−214** |

**Answer.** In 2026, opportunities were legal and timely on all 17 weekends, but none was worth taking on deadline information. The best proposal was LAW→GAS in R13 (expected 9.6, actual −21). All 15 proposals sum to −214 in hindsight, so the threshold correctly blocked them.

**The hindsight ceiling was large but not foreseeable.** The best single 2026 swap would have earned +118 (R13, NOR→ANT), and the typical weekly best was about +32. The current post-qualifying forecast does not see these swings. It is the forecast, not the threshold, that limits Final Fix's value.

**Qualifying information adds little.** The `null_fixblind` arm zeroed every qualifying point and scored 5,677, against 5,690 for the same 5-point threshold with qualifying data.

**The only fired fix was valuable.** In 2024 it earned +96, and never fixing (`null_nofix`) cost 96 points that season.

## Results (net points)

| Arm | Change | 2024 | 2025 | 2026 | Δ 2026 |
|---|---|---:|---:|---:|---:|
| **local_yield** | control (Final Fix threshold = hurdle + 5) | 5,074 | 5,665 | **5,711** | 0 |
| wc_multi | wildcard worth 1.75 weeks | 5,074 | 5,665 | 5,711 | 0 (no decision changed) |
| wc_value | wildcard squad built from value-tilted points | 5,074 | 5,665 | 5,711 | 0 (same squad) |
| null_nofix | never Final Fix | 4,978 | 5,665 | 5,711 | 0 |
| ff_plain | threshold = hurdle | 4,976 | 5,680 | 5,706 | −5 |
| ff_low5 | threshold 5 | 4,976 | 5,651 | 5,690 | −21 |
| null_fixblind | threshold 5, no qualifying info | 4,976 | 5,635 | 5,677 | −34 |
| ff_decay | threshold decays over the last 6 weekends | 4,976 | 5,650 | 5,662 | −49 |
| cal_reserve | existing reserve table on this week's gains | 5,074 | 5,104 | 5,643 | −68 |
| combo | ff_decay + cal_sd + wc_multi + wc_value | 4,976 | 5,069 | 5,629 | −82 |
| cal_discount | future gains × 0.95 per weekend | 5,086 | 5,480 | 5,507 | −204 |
| cal_sd | minus 0.5 × spread of chip gain | 5,074 | 5,104 | 5,456 | −255 |
| cal_se_gate (Qwen4) | skip a chip if its spread exceeds half its gain | 5,074 | 5,281 | 5,361 | −350 |
| null_shuffle ×2 | this week's gains × U(0.5, 1.5) | 5,074–5,086 | 5,031–5,281 | 5,347–5,645 | −66 to −364 |
| **rr** | ridge_rank base (Phase 4B) | 4,982 | 5,471 | **5,885** | +174 |
| rr_wc_multi | | 4,982 | 5,471 | 5,885 | +174 |
| rr_ff_decay | | 4,884 | 5,469 | 5,880 | +169 |
| rr_combo | | 4,975 | 5,103 | 5,571 | −140 |

## What we learned

- **Multi-week chip allocation.** Discounting future gains moved every chip earlier (no negative in R1, triple boost in R5) and lost 204 points. The existing planner's early Triple Boost and Wildcard (R2 and R3) were worth more than any rescheduling tried.
- **Uncertainty-adjusted reserves hoard chips.** cal_reserve and cal_sd pushed Limitless and Triple Boost to rounds 17–21 and left Autopilot unused in 2026. cal_se_gate delayed the Wildcard to R18. All three lost, and they sit inside or below the range of the random chip-noise nulls.
- **Final Fix thresholds.** Lowering the threshold fired fixes that lost on average. In 2024 an earlier low-value fix (R8, −2) also consumed the chip before the +96 opportunity in R9, which is why every lower-threshold arm lost 96–98 points that season. Hindsight values of individual proposals are therefore not additive along a path.
- **Transfers and budget growth.** Treating the Wildcard as multi-week or value-weighted changed no decision. The planner already chose the same weekend, and the value tilt picked the same squad at the only untimed Wildcard (2026 R3). This lever was barely exercised, since the 2024 and 2025 Wildcards fell on timed weekends, where planner arms do not act.
- **Combinations.** Neither pre-registered combination helped: combo lost 82 and rr_combo lost 314 against its base. On the ridge_rank base, Final Fix decay cost 5 and the multi-week Wildcard changed nothing.

## Verification

- **Bases reproduced.** local_yield and rr matched their Phase 4B paths row for row; the harness aborts otherwise.
- **Determinism.** A no-cache rerun matched all 1,420 decisions and all 685 Final Fix assessments.
- **Independent audit** (Claude subagent, own scorer from raw data for all three seasons, every raw hash checked). All 15 checked policy-seasons reproduced exactly: local_yield, ff_plain, ff_low5, rr and combo. There were 0 point discrepancies in 355 rows. Lineups, transfers, penalties, the free-transfer carry, one use per chip, one chip per weekend, chip effects and carried state all passed.
- **Final Fix legality.** All 11 fired fixes were legal, and their scoring matched, including the doubling when the outgoing driver was boosted.
- **fixlog consistency.** All 685 assessments are consistent: every threshold equals the plan rule, and a fix fired exactly when the expected gain exceeded the threshold.
- **Poison test.** Replacing race, actual, sprint and price-change values with garbage left every Final Fix proposal unchanged. Garbling qualifying points changed them, which shows the test is sensitive.
- **Pinned 2026 auditor.** Confirmed local_yield 5,711, ff_plain 5,706, ff_low5 5,690, rr 5,885, combo 5,629 and cal_discount 5,507.
- **Tests.** The full suite passed 1,394 tests with 4 skips and 7 warnings, including the 3 new tests in `tests/test_p4c_chips.py`. One test proves the adjusted planner equals the engine's `plan_calendar` when nothing is adjusted. See the [regression log](../outputs/phase4c/regression.txt).

## New caveats found by the audit

1. **Inactive-asset valuation (pre-existing engine issue; affects the 2024 benchmark figure).** `scripts/hybrid_dynamic.py:32-33` values a held player who has left the game at their last active price.
   - In 2026 this understated the budget by 0.6m, which is conservative.
   - In 2024 and 2025 it overstated the budget (SAR, BEA, OCO, DOO, TSU). At raw prices, the 2024 squads for rounds 18–24 of local_yield, ff_plain, ff_low5 and combo would be unaffordable, short by up to 1.9m. The combo squads for 2025 rounds 7–19 would be short by 0.2–0.5m.
   - BEA's raw price of 13.3 looks anomalous. Pricing him at 15.1 reduces the 2024 shortfall to 0.1m.
   - The 2026 results are unaffected. The engine was not changed; fixing it would alter frozen comparison paths and needs your approval.
2. **Final Fix carry rule is an unverified assumption.** After a fix, the engine carries forward the team and bank from before the swap (`src/fantasy_chip_strategy.py:205-209`). This is documented in `docs/fantasy-season-policy.md`, but no source cites the official game. If the real game keeps the swap, the arms that fired fixes are scored too high, because five fixes were followed by lineups that kept the outgoing driver. The 5,711 and 5,885 paths fired no fix in 2025–26 and are unaffected.

## Local models

| Job | Model | Use | Decision |
|---|---|---|---|
| 912a6be94dc3 | Qwen4 35B | Planner design | Accepted the uncertainty gate (cal_se_gate) |
| 159e43974a2c | Gemma 4 E4B | Luck risks | Accepted the blind Final Fix null |
| 76b31a5db0ac | Qwen4 35B | Results critique | Accepted in part: wording tightened and path non-additivity noted; one misreading rejected |

**Untested idea, recorded for a future pre-registration (Qwen4).** A noise-normalised Final Fix threshold calibrated on 2024–25 only, then frozen before any 2026 or prospective use.

## Next decision

Keep 5,711. The planner's timing choices outperformed every reserve, discount or gate tried. The visible upside is Final Fix: hindsight swaps of about 30 points were available most weekends, but realising them needs a better post-qualifying race forecast, such as one using grid position and pace, evaluated on 2024–25 and prospectively. The follow-up review tests inactive-asset pricing and confirms the Final Fix carry rule.

## Reproduce

~~~powershell
$python = '.\.venv\Scripts\python.exe'
& $python -m scripts.p4c_chips outputs/phase4c/check-r1
& $python -m scripts.p4c_fixreport outputs/phase4c/check-r1 --policy local_yield
& $python -m scripts.audit_fantasy_2026 outputs/phase4c/check-r1/replay.json local_yield outputs/phase4c/check-ly.csv
& $python -m pytest -q
~~~

The screen takes about 20 minutes with three workers.
