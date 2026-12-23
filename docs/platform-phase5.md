# Phase 5 • 20 December 2026

**5,885 remains the 2026 high.** Beating 6,000 takes 116 more whole points. None of the 18 challengers beat the value draft in 2026 while preserving both prior seasons. Keep local_yield as the research reference. No activation or task changes.

[Interactive comparison](../outputs/phase5/r1/dashboard.html) · [All strategies](../outputs/phase5/r1/leaderboard.csv) · [Round ledger](../outputs/phase5/r1/verified.csv) · [Local reviews](../outputs/phase5/reviews.csv) · [Claude design](../outputs/phase5/claude.md)

| Strategy | 2024 | 2025 | 2026 | Total |
|---|---:|---:|---:|---:|
| Value draft | 5,074 | 5,665 | 5,711 | 16,450 |
| Ridge ranking | 4,982 | 5,471 | 5,885 | 16,338 |
| Value draft + chip smoothing | 5,086 | 5,281 | 5,792 | 16,159 |
| Value draft + qualifying Fix | 4,971 | 5,672 | 5,707 | 16,350 |
| Adaptive value + continuation + Fix | 4,971 | 5,281 | 5,729 | 15,981 |
| Recent error gate | 5,074 | 5,665 | 5,711 | 16,450 |
| Error blend | 5,074 | 5,487 | 5,613 | 16,174 |

## What changed decisions

1. **Chip scheduling.** Replan the season using half the estimated next-week lineup advantage from the resulting roster and bank, keeping prices fixed. The smoothing variant also pulls projected positive future gains halfway toward the chip median. Qwen4's separate peak rule defers a chip if its future estimate is higher. Peak tied both controls. Smoothing moved Limitless from Canada to Miami on the value draft (+116 then −35). Other 2026 changes cancelled in aggregate. The 2025 path lost 147 immediately in Australia with a different lineup and no No Negative chip, then lost another 237 net. These are paired path differences, not isolated chip effects.
2. **Post-qualifying Final Fix.** Estimate race-only points using qualifying classification, qualifying points, price and recent form, with a declining uncertainty reserve. Classification is a grid proxy and can miss penalties. The new Fix applied to the value draft made one 2026 swap, Colapinto to Hülkenberg in Abu Dhabi (−4). It made no swap on Ridge. The reserve disappears at the finale. Test a persistent minimum gain on independent data before revisiting this.
3. **Adaptive forecasts.** Drivers and constructors use separate evidence from completed same-season fallback rounds after the opener. Compare rank agreement, value picks, Claude's suggested logistic blend of historical errors and a Gemma-inspired four-round gate shrinking toward form when the advantage is small or noisy. The gate tied the reference and the blend lost 98 in 2026. Combining adaptive value with continuation and Fix gained 18 but lost 103 and 384 in the earlier seasons.

Ridge gained 174 in 2026. Miami and Las Vegas alone contributed 210, leaving −36 across the other rounds. The three-year deficit was 112. Prioritise archived lock-time prices and a prospective paired comparison before tuning further.

## Evidence and limits

The screen used 24, 24 and 23 weekends. Both controls matched every Phase 4B decision. The harness saved 2024–25 before simulating 2026 and ranked by 2026 then aggregate points. These seasons were already explored in earlier phases. Selection on 2026 is retrospective. Only six 2026 weekends had timed hybrid forecasts, 13 had stage labels only and four lacked coverage. The latter 17 use reconstructed forecasts. Timed rounds retain the existing pre-lock engine. Post-Q changes are separate. Prices use the original last-active convention for comparability. Inactive sale values, exact eligibility and availability at lock remain unconfirmed. See [Phase 4 valuation sensitivity](platform-phase4-final.md).

Three Codex workstreams implemented the modules. Eight local assignments covered rule design, edge cases and review. Claude supplied an independent proposal. The chip mutation concern was checked against copied gain rows and the non-mutation test. The local queue retains original statuses alongside review notes.

## Reproduce from the main checkout

Use an unused directory and retain the local Phase 4B archive. The original run is in outputs/phase5/r1. Its protocol records source hashes and arms. Artifacts are local and ignored by Git.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.phase5 outputs/phase5/repeat
.\.venv\Scripts\python.exe -m scripts.phase5_report outputs/phase5/repeat
~~~

The audit checks all 460 season-2026 decisions. The second pass rebuilds budgets and scores from market data across all 1,420 decisions and reconciles the leaderboard. The browser check exercised every season and strategy at 390 and 1440 pixels. The regression run passed 1,405 Python tests with four skips and 63 Node tests. A subsequent focused run passed 15 tests including four additional protocol and blend checks.
