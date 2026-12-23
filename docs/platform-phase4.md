# Phase 4 | Extending the opening value tilt: no gain over 5,711

[Follow-up review of official chip rules and inactive sale prices](phase4/valuation-review.md)

[Pre-registration](../outputs/phase4/plan.md) · [Leaderboard](../outputs/phase4/r1/leaderboard.csv) · [Round events](../outputs/phase4/r1/results/events.csv) · [Independent audit](../outputs/phase4/independent/report.md) · [Harness](../scripts/p4_value.py)

The target of 5,800 was not reached. None of the 15 pre-registered challengers, and none of the four exploratory arms, beat Qwen4's opening-only value draft (`local_yield`, 5,711) without losing points in 2024 or 2025. The best 2026 score was `v5_constructors` at 5,724, 13 points higher, but it lost 203 points in 2024 and 134 in 2025, so it fails the pre-registered candidate rule. `local_yield` remains the challenger and `form_own` (5,682) the control. No model was promoted, no live setting changed, and the forecast task stayed **Disabled** throughout.

## Results (net points)

| Arm | Rule | 2024 | 2025 | 2026 | Δ vs 5,711 |
|---|---|---:|---:|---:|---:|
| v5_constructors | constructors only, weekends 1–5 | 4,871 | 5,531 | **5,724** | +13 |
| **local_yield** | control: opening only | 5,074 | 5,665 | **5,711** | 0 |
| v5_halflife (Qwen4) | cap 0.15 × 0.5^(weekend−1) | 5,074 | 5,531 | 5,696 | −15 |
| v5_fallback | weekends 1–5, untimed weekends only | 5,074 | 5,665 | 5,694 | −17 |
| v5 | weekends 1–5, timed models too | 5,074 | 5,564 | 5,694 | −17 |
| v3 | weekends 1–3 | 5,074 | 5,357 | 5,683 | −28 |
| v5_pooled (Qwen4) | one ratio median across both markets | 5,074 | 5,606 | 5,683 | −28 |
| **form_own** | control | 5,074 | 5,665 | 5,682 | −29 |
| v5_drivers | drivers only | 4,780 | 5,390 | 5,667 | −44 |
| v5_fade | linear fade to 0.03 | 5,074 | 5,489 | 5,580 | −131 |
| v5_budget | v5 + price-growth term | 4,870 | 5,499 | 5,580 | −131 |
| b5 | price-growth term only | 5,074 | 5,284 | 5,484 | −227 |
| v5_holdwc | v5, no Wildcard weekends 2–5 | 5,074 | 5,564 | 5,481 | −230 |
| Nulls | shuffled tilt ×5, reversed tilt | 4,291–4,831 | 5,246–5,384 | 5,361–5,625 | −86 to −350 |

Exploratory arms, declared after r1 and never candidates, were x_v2 at 5,683, x_v2_fallback at 5,683, x_open_con5 at 5,429 and x_open_con5_fallback at 5,429.

## What happened

- **Chip timing dominates the early weekends.** These are single-path contrasts, not controlled effects. Extending the tilt into China gained 16 points (339 vs 323), but most extended arms then skipped the Japan Wildcard into Ferrari and Mercedes and lost 76. v5_constructors kept that Wildcard and moved Triple Boost to round 4 (+56). From round 9 onwards, the arms' combined 2026 scores sit within 133 points of the control (3,643–3,808 against 3,776).
- **Budget growth is not the lever.** Archived prices move about 0.3–0.4m per weekend and correlate with points per million (r 0.30–0.70 by season and market). The extended tilt barely changed team value: 111.7m for v3 against 111.4m for local_yield after six weekends. The explicit price-growth term lowered it to 108.6m for b5 and cost 227 points. Team value does not track points across arms.
- **Transfer flexibility hurt.** Holding the Wildcard past weekend 5 cost 230 points.
- **Applying the tilt to timed hybrid forecasts hurt in 2025.** v5 scored 5,564 against 5,665 for v5_fallback, which differs only by skipping timed weekends.
- **Tilting one market at a time trades seasons.** Constructor-only tilting helped 2026 but damaged both earlier seasons. Driver-only tilting lost in all three.
- **Signal versus nulls is suggestive, not established.** Every real tilt beat all six nulls in 2026, and every null also lost in 2024 and 2025. With six nulls, the best attainable empirical p-value for a single arm is about 1/7, a point Qwen4 raised in its critique.

## Verification

- **Controls reproduced.** The harness aborts unless `form_own` equals the archived path and `local_yield` equals the Phase 3 supplement, and both passed. Rerunning `scripts.p3_local` gave the byte-identical replay SHA-256 `6137e839…ce387d`.
- **Determinism.** The r2 rerun with caching disabled reproduced all 1,420 decision rows of r1 exactly. This refutes Qwen4's cache-key concern.
- **2026 audit.** The pinned `scripts.audit_fantasy_2026` confirmed 5,711, 5,724, 5,694 and 5,682. An independent Claude subagent then wrote its own scorer from the raw archive (SHA-256 verified) without importing any project scorer. It matched local_yield, v5_constructors and form_own exactly, with 0 discrepancies over 69 rows and all legality and continuity checks passing.
- **Audit caveats.** The totals depend on the project's rule that the 2× boost also applies in a Triple Boost week. If 3× replaced 2×, the totals would be 5,666, 5,710 and 5,637. The replay values inactive held drivers at the previous price in R12 and R20, which is conservative. Seat-swap assets such as LAW also add spurious pairs to the budget arms' price fit. Price and active-flag availability at lock remain uncertifiable, as in Phase 3.
- **Tests.** The full suite passed 1,386 tests with 4 skips and 7 warnings, including 4 new tests in `tests/test_p4_value.py`. See the [regression log](../outputs/phase4/regression.txt).
- **Held-out season.** There is no 2022 market capture, so 2023 cannot be replayed and the next season opener is the only clean out-of-sample test.

## Local models

Briefs live in `docs/phase4/` because the swarm refuses `outputs/`. Decisions are recorded in the swarm database.

| Job | Model | Use | Decision |
|---|---|---|---|
| fc346cf82665 | Qwen4 35B | Arm design | Accepted: halflife, pooled and the sign-flip null |
| 24444ceed77d | Qwen4 35B | Results critique | Accepted in part: conclusions softened |
| 4c177b4376cc | Qwen4 35B | Code review of `choose` | Cache finding refuted by r2; window check confirmed |
| 90d9bda42d64 | Qwen3 14B | Price model | Rejected: undefined conversion |
| d63e214df022 | Gemma 4 E4B | Sceptic review | Generic; nothing applied |
| 56149bc8f325 | Coder 14B | Code review | Returned NONE; low evidence |

Qwen4 timed out at the runner's fixed 240 s limit on prompts of roughly 7 KB, or while a three-worker replay held the CPU. Prompts of about 3 KB or less succeeded. Qwen3.8 27B was not loaded.

## Reproduce

~~~powershell
$python = '.\.venv\Scripts\python.exe'
& $python -m scripts.p4_value outputs/phase4/check-r1
& $python -m scripts.p4_value outputs/phase4/check-x1 --set exploratory
& $python -m scripts.p4_value outputs/phase4/check-nocache --no-cache
& $python -m scripts.audit_fantasy_2026 outputs/phase4/check-r1/replay.json local_yield outputs/phase4/check-ly.csv
& $python -m pytest -q
~~~

Each screen takes about 10–20 minutes with three workers. Note that r1's `replay.json` was completed with the pinned joint reference rows after a scoring bug in the first run, and `protocol.json` records the harness hash from before that one-line fix. Its decisions equal the clean r2 rerun.

## Next decision

Keep `local_yield` and `form_own` frozen for the prospective comparison at the next season opener. The pre-registered rule set offers no basis for further retuning on 2024–2026. A future test of chip timing, such as the round-3 Wildcard, should be registered before that season starts.
