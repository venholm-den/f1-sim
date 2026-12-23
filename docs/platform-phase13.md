# Phase 13 • Fantasy transfer and chip decisions

**The historical replay beat 6,200 in all six 2026 scenarios.** The lowest score rose from 6,101 to 6,220. Shared drivers rose from 6,141 to 6,253. Keep the candidate experimental. We developed it after inspecting the same season, and 112 of the 119 points on the original roster came from Monza.

[Explore the dashboard](../outputs/phase13/comparison/dashboard.html) · [Leaderboard](../outputs/phase13/comparison/leaderboard.csv) · [Audited decisions](../outputs/phase13/comparison/verified.csv) · [Confirmation](../outputs/phase13/confirm.log)

## What changed

| Price assumption | 2024 | 2025 | 2026 | Shared drivers 2026 |
|---|---:|---:|---:|---:|
| Last active quote | 5,074 | 5,734 | 6,220 | 6,253 |
| Archived inactive price | 5,020 | 5,734 | 6,220 | 6,253 |
| Last quote plus change | 5,100 | 5,734 | 6,220 | 6,253 |

All earlier season totals match the control. The minimum three-year total at a common price is 16,974. The roster sensitivity removes the disputed driver HIR at round 19 and replans.

The candidate named **Keep boost · 10 pts** uses the existing recent-error strategy and chip planner with three adjustments.

1. Blend any recovered driver-only supplement equally with the existing fallback and retain constructor estimates.
2. On ordinary transfer weekends before the finale, consider reversing one constructor swap when the projected net loss is less than five points. Pay only from spendable funds. The earlier variant skipped all teams with a reserve, even where the change was affordable.
3. On fallback weekends with no scheduled chip, retain the previous 2× driver if still selected and the projected advantage of switching is below ten points. Never use the result to choose the multiplier.

No actual chip dates changed versus the control. Monza produced 51 extra points by keeping Mercedes instead of switching to McLaren, and 61 from doubling Antonelli instead of Norris. The original roster gained another seven in Abu Dhabi by selecting Bearman instead of Hülkenberg. Without the Monza gain the scores would be 6,108 and 6,141. The eight and twelve point margins matched ten, while five delivered a 6,147 floor. Matching totals from correlated scenarios are not independent validation.

## The three experiments

- [Chip timing](../outputs/phase13/chip_paths/README.md) covered five holds and four early Triple Boost choices. Each started from identical resources and replanned to season end at original prices. The best individual change scored 6,129. Triple Boost in São Paulo earned 91 immediately and lost 63 later. Deferring the Japan Wildcard lost 581 overall.
- [Transfer opportunity cost](../outputs/phase13/transfers/summary.csv) covered 13 eligible ordinary transfer holds. Round 20 required selling inactive HIR. Four holds improved the final score. Bahrain was best at 6,144, losing 40 immediately and gaining 83 later. Holding in China lost 770 and reduced final purchasing power by 20.8 million. These isolated changes cannot be added together.
- [Coverage](../outputs/phase13/coverage/README.md) checked 43 prospective snapshots and 51 legacy files. Bahrain and Abu Dhabi provided 44 additional driver forecasts before the historical lock proxy. None of the prospective constructor summaries was sealed with its driver forecast. The separate six timed hybrid weekends remain unchanged. Historical timestamps and market availability are not independently attested.

## Audit and reproduction

Base 0a5bd9cde8b692b213fa4715ed72cabecb0445d5 plus working Phase 12. Three Codex workers tested the historical branches and evidence. [Claude](../outputs/phase13/claude.md) proposed transfer banking and deferred chip thresholds. Three local models completed [ten design, test and review tasks](../outputs/phase13/reviews.csv). The final retention and boost experiments were exploratory follow-ups after reviewing 2026 results.

The dashboard ranks 22 strategies and 6,204 decisions by passing the strict six-path target without earlier regressions, then minimum 2026 score and minimum three-year aggregate. All 264 combinations reconciled at 390 and 1440 pixels. An independent sequential rerun carried the chosen multiplier into the next decision and matched the winning ledger across 282 rows. The full regression run recorded 1,541 passes, four skips and seven warnings. Twelve focused tests passed including two added after the full run began.

Use a separate checkout with the same pinned data and a fresh Phase 13 output directory. Keep existing evidence intact.

~~~powershell
$python = '.\.venv\Scripts\python.exe'
& $python -m scripts.p13_coverage
& $python -m scripts.p13_chip_paths
& $python -m scripts.p13_transfers
& $python -m scripts.p13_policy outputs/phase13/r1
& $python -m scripts.p13_retention outputs/phase13/r2
& $python -m scripts.p13_boost
& $python -m scripts.p13_reserve
& $python -m scripts.p13_confirm
& $python -m scripts.p13_publish
& $python -m pytest -q (Get-ChildItem tests/test_p13*.py).FullName
~~~

Next, freeze the rule for a prospective shadow comparison. Record driver and constructor projections together before lock, compare the control and candidate on every new weekend and track the largest single-week contribution. No activation, deployment or scheduling changes.
