# Phase 3 | 5,711 points in the 2026 Fantasy replay

[Interactive comparison](../outputs/phase3/report.html) · [Winning team by round](../outputs/phase3/results/winning-team.csv) · [Independent ledger](../outputs/phase3/independent.csv) · [All strategies](../outputs/phase3/results/comparison.csv)

The new high is 29 points above the 5,682 form benchmark and 11 above 5,700. A Qwen4 suggestion to favour projected points per million at the opening draft produced the only result above the target. Treat it as a challenger for prospective evaluation. No live setting or task was changed.

## The difference was over by Japan

| Round | Form | Value draft | Net gain | Explanation |
|---|---:|---:|---:|---|
| Australia | 159 | 177 | +18 | Base points increased from 109 to 127. Both boosted VER for 50. |
| China | 312 | 323 | +11 | Base points rose by 21. Same 73 bonus points. Three transfers cost 10. |
| Japan to Abu Dhabi | 5,211 | 5,211 | 0 | The Japan Wildcard brought both teams back to the same squad and bank. |
| Season | 5,682 | 5,711 | +29 | Two wins and 21 ties. |

Opening team **BEA, HAD, HUL, OCO, VER**, constructors **HAA and RED**, VER doubled. Cost $99.9m. In China it sold HAD, HUL and RED for RUS, SAI and VRB. The extra transfer cost 10 points. RUS received 2× and VER 3×. The resulting 500 points through two weekends compare with 471 for form.

All 69 other weekend scores and closing states across three seasons matched the form benchmark. Excluding Australia leaves an 11-point advantage, and excluding 2026 leaves zero. Both gains precede the six timed hybrid rounds. This experiment supplies no evidence that the live race forecast improved.

## Method

Working tree based on 0a5bd9cde8b692b213fa4715ed72cabecb0445d5. [The plan](../outputs/phase3/plan.md) ranked every policy on 2026 net score and broke ties using the three-year total. Each policy followed the same 24, 24 and 23 weekends in round order with its own cash, holdings, transfers, boost and chip inventory. The main screen reproduced both archived control paths exactly. The separate local panel reused the pinned joint reference for comparison. All 15 paths passed continuity checks. The independent 2026 scorer checked 345 decisions against the archived asset and session totals. Earlier years use the normal project scorer.

- [Opening](../scripts/p3_draft.py) tested balancing driver and constructor expectations and rewarding nearby affordable substitutions.
- [Projections](../scripts/p3_projection.py) tested pooling downside and a regularised regression using price, historical form and qualifying. These operate on post-draft fallback rounds only.
- [Transfers](../scripts/p3_moves.py) tested saving a transfer and choosing among ordinary lineups using discounted next-week optimisation at projected prices. It keeps the existing chip recommendation. The future value is a two-round approximation.
- [Primary screen](../scripts/phase3.py) included six individual alternatives plus all pairs and the triple combination of the first variant from each family.
- [Local supplement](../scripts/p3_local.py) was defined before the primary leaderboard was available. Qwen4 supplied the value concept. For each asset type separately, divide empirical Bayes points by current price, subtract the median ratio, divide by the square root of the number of assets and clamp to ±0.15. Multiply opening points by one plus this adjustment. This is a selection preference. Gemma supplied the equal-weight history hypothesis. Its variant removed age decay while keeping shrinkage. Both were tested alone and together without changing later settings to fit the scores.

## Findings

| Strategy | 2024 | 2025 | 2026 | Δ vs form in 2026 |
|---|---:|---:|---:|---:|
| Qwen4 value draft | 5,074 | 5,665 | 5,711 | +29 |
| Form benchmark | 5,074 | 5,665 | 5,682 | 0 |
| Two-week transfers | 5,074 | 5,665 | 5,682 | 0 |
| Team balance and transfers | 5,074 | 5,665 | 5,650 | −32 |
| Both local rules | 5,074 | 5,665 | 5,648 | −34 |
| Gemma equal ages | 5,074 | 5,665 | 5,643 | −39 |
| Joint control | 5,102 | 5,665 | 5,607 | −75 |
| Ridge projection | 5,074 | 5,471 | 5,597 | −85 |
| Transfer reserve | 5,074 | 5,665 | 5,587 | −95 |
| Recovery with or without transfers | 5,074 | 5,665 | 5,487 | −195 |
| All three primary variants | 5,074 | 5,665 | 5,410 | −272 |
| Team balance | 5,074 | 5,665 | 5,356 | −326 |
| Team balance and recovery | 5,074 | 5,665 | 5,323 | −359 |
| Draft flexibility | 5,074 | 5,665 | 5,289 | −393 |

[Forecast errors](../outputs/phase3/results/forecast_errors.csv) cover the same 16 post-opening fallback weekends in 2026, weighting weekends equally. Ridge cut driver MAE from 11.833 to 11.380 and constructor MAE from 18.135 to 17.706. The season lost 85 points. In Italy it picked ALO, LEC and STR in place of BOR, COL and HUL with identical constructors and boost. That round alone cost 88 points. Evaluate future models on the drivers at the actual decision boundary, especially close alternatives, and on final net points.

## Limits and next decision

Archived prices match the ledger. The [source limitations](audit-fantasy-2026.md) remain. Prices and active flags are reconstructed, and the exact availability of each quote at lock cannot be certified. The opening weekend has no timed hybrid forecast. China has stage-only evidence. Repeated inspection of these seasons and selection among 13 challengers introduce selection bias. Keep both drafts for a prospective comparison at the next eligible season opener and freeze each through the first reset.

Claude flagged price availability, post-qualifying inputs and continuity. Inspection confirmed that the later market forecast uses calendar details and prior outcomes, and the separate Final Fix logic uses qualifying points plus prior race results. The winning path never used Final Fix. [Negative checks](../outputs/phase3/falsification.txt) rejected a missing weekend, corrupted bank, waived transfer fee and ineligible driver. [Local reviews](../outputs/phase3/reviews.csv) include one truncated transfer suggestion which was discarded. Model-generated code was reviewed as text.

## Reproduce

Use fresh destination directories from the main checkout. Generated reports remain local under outputs/phase3.

~~~powershell
$python = '.\.venv\Scripts\python.exe'
& $python -m scripts.phase3 outputs/phase3/check-main
& $python -m scripts.p3_local outputs/phase3/check-local
& $python -m scripts.phase3_report outputs/phase3/check-main outputs/phase3/check-local outputs/phase3/check-results
& $python -m scripts.audit_fantasy_2026 outputs/phase3/check-local/replay.json local_yield outputs/phase3/check-winner.csv
& $python -m pytest -q
~~~

## Verification

The supplement reran to a byte-identical replay, SHA-256 6137e839a516e23fd40f9b61f7a4753b9d4a1b06380e314a7738bbf299ce387d. The [full suite](../outputs/phase3/regression.txt) passed 1,382 tests with four skips and seven warnings. The [report check](../outputs/phase3/browser.txt) exercised all 90 combinations of policy, season and desktop or mobile width. No app package was rebuilt.
