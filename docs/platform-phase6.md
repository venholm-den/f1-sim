# Phase 6 • 20 December 2026

**Ridge plus pace scored 5,973**, up 88 from Phase 5 and 28 short of beating 6,000. Value draft plus flexibility led on three-season points. Keep both as research candidates. No production changes.

[Dashboard](../outputs/phase6/r1/dashboard.html) · [Leaderboard](../outputs/phase6/r1/leaderboard.csv) · [Verified rounds](../outputs/phase6/r1/verified.csv) · [Paired changes](../outputs/phase6/r1/paired.csv) · [Local reviews](../outputs/phase6/reviews.csv) · [Claude proposal](../outputs/phase6/claude.md)

| Strategy | 2024 | 2025 | 2026 | Total |
|---|---:|---:|---:|---:|
| Ridge + pace | 4,982 | 5,456 | 5,973 | 16,411 |
| Ridge | 4,982 | 5,471 | 5,885 | 16,338 |
| Value draft + flexibility | 5,074 | 5,734 | 5,776 | 16,584 |
| Value draft + growth | 5,074 | 5,665 | 5,737 | 16,476 |
| Value draft | 5,074 | 5,665 | 5,711 | 16,450 |

Rank all 11 policies by 2026 then total. Only value draft + flexibility and value draft + growth beat 5,711 without losing points against the value draft in either earlier season. These retrospective comparisons reuse seasons already seen in development. The largest single gain exceeds the entire improvement for each leading candidate. Removing Italy's +155 from the recorded Ridge plus pace differences leaves −67 against Ridge. Removing Abu Dhabi's +108 leaves −43 for flexibility against value draft. This sensitivity check holds subsequent decisions fixed.

## Forecasts

[All-round check](../outputs/phase6/shadow.csv) · [Fallback-only results](../outputs/phase6/r1/accuracy.csv)

The correction combines recent qualifying scores and ordinary race points with a market estimate of negative-result risk. Negative points include other causes besides retirement. Each model was evaluated on 68 post-opening weekends, averaging asset errors within each market then weighting weekends equally. Ridge driver MAE fell from 10.597 to 10.390 and constructor MAE from 16.909 to 16.705. Driver ranking correlation slipped from 0.574 to 0.573 overall. For the 16 affected 2026 weekends, driver MAE fell from 11.738 to 11.558 and constructor MAE from 18.216 to 17.964.

Season replays preserved the opener, post-Q policy and timed hybrid forecasts. This left only two adjustable rounds in 2024, three in 2025 and 16 in 2026. In 2026 six rounds were timed, 13 stage-labelled and four missing, including the opener. Later timed decisions inherit earlier holdings. Archived active quotes and last-active sale values are reconstructions. Exact lock-time prices, availability and lineup eligibility remain uncertain.

## Purchasing power

[Price tests](../outputs/phase6/prices.csv) cover 2,012 asset observations across the three seasons, excluding openers and finales. Growth estimates use prior same-season revaluations for similar prices and three-appearance points per million, with shrinkage. In 2026 mean absolute price errors fell from $0.365M to $0.288M per driver and from $0.410M to $0.260M per constructor against predicting zero change. Utility discounts four future rounds by 20% per round. On Ridge plus pace, adding growth cost 155 points in 2026.

The Qwen4-inspired alternative charges 0.1 points per million spent for each of up to four remaining future rounds. This isolates its flexibility suggestion. Both utilities feed the lineup solver, including boosts and temporary lineups. They are excluded from forecast errors. Value draft + flexibility gained $4.9M in final-round 2026 purchasing power and 65 points (+59 roster including protection, +26 bonuses, −20 fees). In 2025 it gained 69 points despite $6M less purchasing power at the finale.

## Gap audit

[Original Ridge](../outputs/phase6/gap.md) · [New Ridge plus pace](../outputs/phase6/r1/pace_gap.csv) · [Claude boost comparison](../outputs/phase6/r1/boost.csv)

Perfect boost reassignment on Ridge was worth 116. On Ridge plus pace the ceiling was +105 across six rounds. Switching the Bahrain boost to Verstappen alone would have gained 28 in hindsight. Claude's pre-lock disagreement tilt changed zero choices against the equal-mean pick on the tested squads. Automatic boosts and Final Fix were excluded and any triple choice was fixed. One-slot substitutions and chip moves are independent hindsight comparisons with future effects omitted. Do not add them to projected points.

## Reproduction

Use the main checkout with the Phase 5 archive. Keep the original r1 folder. Gap and shadow commands regenerate derived CSV and Markdown files under outputs/phase6. The main replay requires an unused output directory.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.p6_gap
.\.venv\Scripts\python.exe -m scripts.p6_shadow
.\.venv\Scripts\python.exe -m scripts.phase6 outputs/phase6/repeat
.\.venv\Scripts\python.exe -m scripts.phase6_report outputs/phase6/repeat
~~~

Both archived controls reproduced. Budget, transfer and scoring checks reconciled all 781 decisions. The browser check covered 66 season, strategy and viewport combinations plus both drilldowns. Regression run passed 1,417 Python tests with four skips and 63 Node tests. Subsequent focused checks passed 11 tests. Three Codex workers built the research modules, Claude supplied the boost proposal and local models completed 12 design and review assignments.

Next, freeze the candidates for prospective comparison. Evaluate boost choices on identical squads and record contemporaneous price evidence before considering any deployment.
