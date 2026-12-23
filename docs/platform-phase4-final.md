# Phase 4 consolidated | 5,711 stands; nothing promoted

[Interactive dashboard](../outputs/phase4-final/dashboard.html) · [Leaderboard (CSV)](../outputs/phase4-final/leaderboard.csv) · [Leaderboard (Markdown)](../outputs/phase4-final/leaderboard.md) · [Reproducibility](../outputs/phase4-final/reproducibility.txt) · [Final independent audit](../outputs/phase4-final/independent/report.md)

Detailed reports: [Phase 4 value tilt](platform-phase4.md) · [Phase 4B decision-focused prediction](platform-phase4b.md) · [Phase 4C chip planner](platform-phase4c.md)

[Codex valuation review](phase4/valuation-review.md) · [Corrected dashboard](../outputs/phase4-review/dashboard.html)

## Outcome

- **Benchmark unchanged: `local_yield` at 5,074 / 5,665 / 5,711.** This is Qwen4's opening value draft from Phase 3.
- **The 5,800 target was not reached by any eligible strategy.** The screen covered 34 primary challengers, nine exploratory strategies, 15 null comparisons, three controls or references and the benchmark. None passed the pre-registered rule: beat 5,711 in 2026 without losing points in 2024 or 2025.
- **The strongest 2026 score is `ridge_rank` at 5,885 (+174), but it is rejected.** It lost 92 points in 2024 and 194 in 2025. The 2026 round-bootstrap 95% interval is −152 to +554. +134 of its +174 came from weekends where chip timing differed, and its lineup-only gain from identical states was +6.
- **No model was promoted, deployed or activated.** The scheduled forecast task remained **Disabled** throughout.

## Leaderboard (top of 62 rows; full table in the dashboard and CSV)

| Phase | Arm | Role | 2024 | 2025 | 2026 | Δ 2026 | Driver MAE | Spearman | Regret |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 4B | ridge_rank | challenger (fails 2024–25) | 4,982 | 5,471 | 5,885 | +174 | 11.04 | 0.596 | 84.5 |
| 4C | rr_ff_decay | challenger (fails) | 4,884 | 5,469 | 5,880 | +169 | 11.04 | 0.596 | 84.5 |
| 4 | v5_constructors | challenger (fails) | 4,871 | 5,531 | 5,724 | +13 | 11.20 | 0.582 | 93.1 |
| — | **local_yield** | **benchmark** | **5,074** | **5,665** | **5,711** | 0 | 11.20 | 0.582 | 93.1 |
| 4B | transfer_margin | challenger (never fired) | 5,074 | 5,665 | 5,711 | 0 | 11.20 | 0.582 | 93.1 |
| 4C | wc_multi / wc_value | challenger (no change) | 5,074 | 5,665 | 5,711 | 0 | 11.20 | 0.582 | 93.1 |
| 4C | ff_plain | challenger | 4,976 | 5,680 | 5,706 | −5 | 11.20 | 0.582 | 93.1 |
| 4 | v5_halflife (Qwen4) | challenger | 5,074 | 5,531 | 5,696 | −15 | 11.21 | 0.581 | 93.1 |
| 4 | v5 | challenger | 5,074 | 5,564 | 5,694 | −17 | 11.27 | 0.580 | 93.1 |
| 4 | form_own | control | 5,074 | 5,665 | 5,682 | −29 | 11.20 | 0.582 | 93.1 |
| 4B | ridge | challenger | 5,074 | 5,471 | 5,626 | −85 | **10.72** | 0.596 | 91.4 |
| 4B | team_sum | challenger | 5,074 | 5,519 | 5,384 | −327 | 11.20 | 0.582 | 86.9 |
| 4B | transfer_gate (Qwen4) | challenger | 5,074 | 5,758 | 5,226 | −485 | 11.20 | 0.582 | 93.1 |

Accuracy covers the 21 untimed post-opening weekends. Arms that only change chips, boosts or transfers share the benchmark's projection, so they share its accuracy. Regret is the hindsight-optimal 5+2 score minus the actual score of the projection's own unconstrained team.

## Successful and rejected models

**Kept (not promoted)**
- `local_yield`: the benchmark and the prospective challenger, with `form_own` (5,682) as its control.

**Promising but rejected under the rule**
- `ridge_rank`: worth a prospective test only, because its in-sample gain comes from chip timing.

**Rejected: Phase 4, value tilt extensions**
- v3, v5, v5_fallback, v5_fade, v5_halflife, v5_pooled, v5_drivers and v5_constructors.
- b5 and v5_budget (price growth), and v5_holdwc.
- Post-hoc arms: x_v2 and x_open_con5.

**Rejected: Phase 4B, decision-focused prediction**
- ridge, eb_shrink, downside, team_sum and risk_combo.
- boost_median and boost_q25.
- transfer_margin (vacuous) and transfer_gate.
- All five chip-locked follow-ups.

**Rejected: Phase 4C, chip planner**
- ff_plain, ff_decay and ff_low5.
- cal_discount, cal_reserve, cal_sd and cal_se_gate.
- wc_multi and wc_value (no decision changed).
- combo, rr_ff_decay, rr_wc_multi and rr_combo.

**Nulls**
- Shuffled value tilts, permuted projections, hold-team, shuffled chip gains, never Final Fix, and Final Fix blind to qualifying.
- Every null scored below the benchmark, except null_nofix, which tied it in 2025–26 and lost 96 in 2024.

## Lessons

1. **MAE is the wrong target.** The best-MAE model (ridge) lost 85 points. Ordering and magnitude both matter, and close-pair ranking accuracy is only 0.56–0.59 for every projection.
2. **Chip timing dominates.** It decides most early-season and path-level differences, including the Japan Wildcard in Phase 4 and the Limitless timing behind ridge_rank. Single-weekend lineup gains rarely survive a full path.
3. **Reserves and transfer restrictions lose.** The existing planner's early chip use and free transfers are valuable: reserves cost 68–350 points and transfer restrictions 485–703.
4. **Final Fix is limited by the forecast, not the threshold.** It was legal on 17 weekends in 2026, but deadline-time proposals were poor, summing to −214 in hindsight. The hindsight weekly best swap is about +32.
5. **Local models contributed real ideas.** None won, so they need verification:
   - **Contributions:** Qwen4 35B supplied the original winning value draft (Phase 3), plus halflife, pooled, transfer_gate and cal_se_gate.
   - **Critiques:** two of its critiques changed conclusions.
   - **Failures:** most of its code-review "bugs" were false positives. Gemma was mostly generic, but supplied the blind Final Fix null.

## Verification (consolidated)

- **Tests.** Python passed 1,394 tests with 4 skips and 7 warnings ([log](../outputs/phase4-final/python-tests.txt)). JavaScript passed 63 of 63 with `node --test tests/*.test.cjs` ([log](../outputs/phase4-final/js-tests.txt)).
- **Reproducibility of the winning experiment.**
  - A fresh rerun of the Phase 3 benchmark gave the byte-identical replay SHA-256 `6137e839…ce387d`.
  - A fresh rerun of the Phase 4B screen on final code matched all 1,136 decisions. ridge_rank reproduced 4,982 / 5,471 / 5,885.
  - Each phase also passed a no-cache determinism rerun: Phase 4 matched 1,420 rows, Phase 4B 1,136 and Phase 4C 1,420 (plus 685 Final Fix assessments).
- **Independent audits.**
  - The pinned `audit_fantasy_2026` confirmed every headline 2026 figure.
  - Separate Claude subagents wrote scorers from the raw archives. They matched every audited policy, with 0 point discrepancies, in each phase, and the Phase 4C audit covered all three seasons.
  - Poison tests found no look-ahead.
  - **Final audit of the strongest 2026 strategy (fresh rerun).**
  - A new clean-room scorer was written from the hash-checked raw archive without reusing earlier audit code. It confirmed ridge_rank 5,885 and local_yield 5,711.
  - The all-season scorer confirmed ridge_rank 4,982 / 5,471 / 5,885 and local_yield 5,074 / 5,665 / 5,711.
  - The two scorers agree on every round and every flag. The only discrepancy is the known conservative 0.6m inactive-asset budget understatement (HAD R12, HIR R20).
  - No leakage was found in the ridge_rank pipeline.
  - Candidate rule: fail. Two chip moves alone (R4 Limitless +116, R21 No Negative +94) exceed its whole 2026 gain.
  - See the [report](../outputs/phase4-final/independent/report.md).
- **Dashboard.** A browser check covered light and dark mode at 390 and 1440 px, every filter combination and all 62 rows × 3 seasons. It found no page errors and no horizontal overflow ([log](../outputs/phase4-final/browser.txt)). Contrast passed WCAG AA after one dark-mode fix, and the gain/loss colours are colourblind-safe.

## Limitations

- **In-sample selection.** Three seasons were inspected repeatedly and about 60 arms compared. Any gain needs a prospective test.
- **Data provenance.**
  - The post-season capture includes round-specific prices and active flags. Their exact availability before each lock is uncertain.
  - Quote availability at lock cannot be certified.
  - There is no 2022 market capture, so 2023 cannot be replayed.
- **Confirmed 2026 rules.** The ordinary double boost and triple boost apply to different drivers. Final Fix restores the original team after the race. [Official Fantasy FAQ](https://fantasy.formula1.com/en/faqs)
- **Inactive-asset valuation (`scripts/hybrid_dynamic.py:32-33`).**
  - The engine values a held player who has left the game at their last active price.
  - This understates some 2026 budgets. Reoptimising with the extra funds lowered the value draft score by 79 points.
  - It overstates some 2024 budgets, so at raw prices local_yield's 2024 squads in rounds 18–24 are up to 1.9m over. A suspect BEA raw price is partly responsible.
- **Planner coverage.** Chip-planner changes act only on untimed weekends. 2024 and 2025 have only 2 and 3 such post-opening weekends, so earlier seasons test those changes weakly.
- **Approximate bootstrap.** The bootstrap intervals treat rounds as independent.

## Recommended next priorities

1. **Verify historical sale prices.** The [valuation replay](phase4/valuation-review.md) quantifies the Bearman discrepancy. Keep the alternative results labelled until a contemporaneous quote is available.
2. **Run a prospective test at the next season opener.** Freeze `local_yield` against `form_own`, and register `ridge_rank` against form ordering with chip value judged over the remaining season. Pre-register endpoints and the decision rule before the first lock.
3. **Build a better post-qualifying race forecast for Final Fix.** Use grid position and pace, and evaluate it on 2024–25 before any 2026 or live use. This is the only lever where deadline-time value visibly exists.
4. **Build a season-level chip-value model.** Score a chip decision over the rest of the season, not one weekend. Qwen4's noise-normalised Final Fix threshold, calibrated on 2024–25 only, is a candidate.
5. **Keep experimental models disabled.** Follow `docs/accuracy-improvements.md` promotion gates.

## Files added in Phase 4 (all untracked; no existing tracked file was modified)

- **Harnesses.**
  - `scripts/p4_value.py`, `scripts/p4b_decision.py` and `scripts/p4c_chips.py`.
  - Metrics and reports in `scripts/p4b_metrics.py`, `scripts/p4c_fixreport.py` and `scripts/p4_consolidate.py`.
- **Tests.** `tests/test_p4_value.py`, `tests/test_p4b_decision.py` and `tests/test_p4c_chips.py`.
- **Docs.**
  - `docs/platform-phase4.md`, `docs/platform-phase4b.md`, `docs/platform-phase4c.md` and this file.
  - Local-model briefs and review excerpts in `docs/phase4/`. They live there because the swarm refuses `outputs/`.
- **Evidence (git-ignored, local only).**
  - `outputs/phase4/`, `outputs/phase4b/` and `outputs/phase4c/`: replays, pre-registrations, logs and independent audits.
  - `outputs/phase4-final/`: dashboard, leaderboard, reruns, test logs and the final audit.
  - The swarm decisions are recorded in `outputs/local_swarm`.
- **`HANDOFF.md`.** Updated.
- **Pre-existing uncommitted changes.** These 12 tracked modifications and earlier untracked work were left untouched.

## Reproduce the consolidation

~~~powershell
$python = '.\.venv\Scripts\python.exe'
& $python -m scripts.p4b_metrics outputs/phase4/r1/replay.json outputs/phase4-final/metrics-phase4
& $python -m scripts.p4b_metrics outputs/phase4/x1/replay.json outputs/phase4-final/metrics-phase4x
& $python -m scripts.p4b_metrics outputs/phase4c/r1/replay.json outputs/phase4-final/metrics-phase4c
& $python -m scripts.p4b_metrics outputs/phase4b/locked/replay.json outputs/phase4-final/metrics-phase4b-locked
& $python -m scripts.p4_consolidate
& $python -m pytest -q
node --test tests/*.test.cjs
~~~
