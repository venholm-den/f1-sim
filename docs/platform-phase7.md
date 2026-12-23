# Phase 7 • 20 December 2026

**6,101 points on the original 2026 reconstruction, 5,925 on both alternative price replays.** The improvement over Phase 6 survived the price change. Crossing 6,000 depended on the valuation convention. Keep the candidates offline.

[Interactive dashboard](../outputs/phase7/r1/dashboard.html) · [Leaderboard](../outputs/phase7/r1/leaderboard.csv) · [Verified rounds](../outputs/phase7/r1/verified.csv) · [Paired comparisons](../outputs/phase7/r1/paired.csv) · [Local reviews](../outputs/phase7/reviews.csv) · [Claude proposal](../outputs/phase7/claude.md)

| Strategy | 2024 | 2025 | 2026 | Combined |
|---|---:|---:|---:|---:|
| Ridge pace + fixed spending penalty | 4,982 | 5,394 | 6,101 | 16,477 |
| Ridge pace + adaptive penalty + median boost | 4,982 | 5,568 | 5,989 | 16,539 |
| Ridge pace + adaptive penalty | 4,982 | 5,576 | 5,973 | 16,531 |
| Phase 6 Ridge pace | 4,982 | 5,456 | 5,973 | 16,411 |
| Adaptive penalty + Qwen boost | 5,124 | 5,565 | 5,953 | 16,642 |
| Value draft + flexibility | 5,074 | 5,734 | 5,776 | 16,584 |
| Value draft | 5,074 | 5,665 | 5,711 | 16,450 |

All 12 policies ranked by 2026 then total. Only the existing value draft plus flexibility improved on 5,711 with no loss in either prior year. None of the nine new variants passed this rule. Qwen plus adaptive had the highest aggregate, but fell 100 short of value draft in 2025 and its 2024 purchases failed the alternative price checks.

## Budget and robustness

The fixed rule subtracts 0.1 projected points per million spent for each of up to four future rounds. The adaptive rule scales the charge by bank pressure against twice the historical mean absolute price move, with a discount for spare transfers. Gemma's fixed comparison uses 0.15 per million plus a common horizon term. These are solver utilities, not forecast corrections. They affect fallback roster, multiplier and chip selection after the opener. Timed rounds retain the hybrid roster engine and carry earlier decisions forward.

In 2026 the fixed strategy gained 128 against Ridge pace, including 47 on timed weekends. Eight gains, five losses and ten ties. The roster including No Negative gained 162, boost bonuses lost 34 and fees were unchanged. Removing Abu Dhabi's 83-point gain while holding the remaining path fixed leaves +45. Final-round purchasing power increased by $8M. The same rule lost 62 in 2025.

[Fixed purchase checks](../outputs/phase7/r1/stress.csv) found eight funding gaps across 72 paths, all in 2024. The original 6,101 purchases remained affordable under both alternatives. [Replanning](../outputs/phase7/r1/replanned.csv) is a different test. Replacing the last active sale value with the inactive listing or last price plus recorded change altered decisions starting at round 12. The fixed rule scored 5,925 against 5,804 under both alternatives (+121). Exact lock-time sale quotes remain unresolved. The entire screen is retrospective and seasons were inspected in earlier phases.

## Multipliers

[Matched decisions](../outputs/phase7/matched.csv) hold Ridge pace squads and prior boost fixed. Exclude openers, Autopilot and Final Fix. The median rule shrinks six recent sprint-normalised results toward the projected score and incorporates protection. In 2026 switching Antonelli to Norris in Spain lost 12, switching Antonelli to Verstappen in Bahrain gained 28. Claude's clipped moving average with a three-point switching margin lost 12. Qwen's historical forecast mean with a capped error adjustment lost 20. Each rule was also tested on evolving paths with and without adaptive spending. Boost overlays use the joint opening forecast on timed weekends. The recorded lineup is authoritative for settlement. Underlying solver expectations and rolling proposals precede the overlay.

## Historical coverage

[Coverage audit](../outputs/phase7/coverage.md) · [71-weekend evidence ledger](../outputs/phase7/coverage.csv)

The practice audit identified six additional timed practice records on unresolved weekends and confirmed two known driver-only summaries. No additional full hybrid forecasts were established. The original split stays at 21, 20 and six timed weekends. In 2026, 13 had stage labels only and four were missing. Event-specific cutoffs are proxies. Archive timestamps cannot establish that every input was actionable at lock.

## Validation and replay

Three Codex workstreams, one Claude design and nine local model tasks. All three controls reproduced. Independent budget and score checks reconciled 852 decisions, plus 138 for the 2026 price replays. Browser checks covered all 72 season, strategy and viewport combinations. Python regression passed 1,429 tests with four skips. Ten focused tests passed including the subsequent sale price check. Node passed 63.

Use the main checkout. Preserve the ignored outputs folder and pinned Phase 6 archive. The coverage and matched commands refresh derived reports. The main replay requires a fresh directory. The repricing script currently targets the original r1 folder.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.p7_coverage
.\.venv\Scripts\python.exe -m scripts.p7_matched
.\.venv\Scripts\python.exe -m scripts.phase7 outputs/phase7/repeat
.\.venv\Scripts\python.exe -m scripts.phase7_report outputs/phase7/repeat
.\.venv\Scripts\python.exe -m scripts.p7_reprice
.\.venv\Scripts\python.exe -m scripts.phase7_report outputs/phase7/r1
~~~

Next priority is contemporaneous inactive sale evidence, followed by prospective side-by-side testing of the fixed rule and value draft plus flexibility.
