# Phase 4 review | Inactive holdings and chip rules

**Retain the original 5,711 as the historical comparison.** The 5,885 ridge ranking result loses ground in both earlier years under all three pricing rules. The original control depends on how a team can sell an inactive driver. Its reconstructed 2026 score drops to 5,632 with the archived sale price.

[Reviewed dashboard](../../outputs/phase4-review/dashboard.html) · [Valuation totals](../../outputs/phase4-review/prices/annual.csv) · [Independent ledger](../../outputs/phase4-review/prices/audit.csv)

## Rule resolution

The [official 2026 Fantasy FAQ](https://fantasy.formula1.com/en/faqs) confirms that Final Fix restores the original roster after the race. An incoming driver inherits the outgoing driver's boost for the remaining action. During Triple Boost, a second driver keeps the ordinary double multiplier. The [official opening weekend guide](https://www.formula1.com/en/latest/article/f1-fantasy-strategist-preview-what-you-need-to-know-ahead-of-the-australian.2jUBPzbfbMUyXzxxLETJus) also confirms this allocation. Both match the replay. The FAQ describes inactive-driver transfers and penalties but leaves their precise sale price unresolved.

## What changes with different prices

All comparisons use the same archived Phase 4B fallback projections and replay timed decisions, transfers, boosts, chip timing and settlement chronologically. Only the price assigned to a held driver missing from the active field varies. The original setting reproduced every field of both archived decision paths.

| Sale value | Policy | 2024 | 2025 | 2026 | Three seasons |
|---|---|---:|---:|---:|---:|
| Last active price | Value draft | 5,074 | 5,665 | 5,711 | 16,450 |
| Last active price | Ridge ranking | 4,982 | 5,471 | 5,885 | 16,338 |
| Current archive row | Value draft | 5,020 | 5,665 | 5,632 | 16,317 |
| Current archive row | Ridge ranking | 4,982 | 5,471 | 5,875 | 16,328 |
| Previous price plus listed change | Value draft | 5,100 | 5,665 | 5,632 | 16,397 |
| Previous price plus listed change | Ridge ranking | 4,982 | 5,471 | 5,875 | 16,328 |

The three-season lead changes from 112 points for the value draft to 11 for ridge ranking under current archived quotes. Applying the listed price change instead gives the value draft a 69-point lead. Ridge ranking misses the earlier-season requirement even when it wins on aggregate.

- In 2024 Bearman's Haas entry at round 17 shows 15.0m with a +0.1m change. The same identifier then shows 13.3m while inactive at round 18 and again when active at round 21. The continuity estimate is 15.1m. The 1.8m difference shifts the value draft's 2024 outcome by 80 points across the two alternatives. Only a contemporaneous sale quote could establish the correct price.
- In 2026 Hadjar's round 11 value of 13.9m plus 0.6m agrees with the inactive round 12 price of 14.5m. Both policies have an extra 0.6m in round 12 under the two alternative rules. Reoptimisation changes the value draft's points first in round 16 and ridge ranking's first in round 15. A smaller initial budget can still produce a higher realised season score.
- The 2025 scores match under all three settings. Prices and active flags come from retrospective captures. These scenarios measure sensitivity to the valuation assumption.

## Review and reproduction

The dashboard now distinguishes 34 primary challengers, nine exploratory strategies, 15 null comparisons including the chip-locked shuffle, two controls, one reference and one benchmark. All 62 rows reconcile against their weekend scores. The original 2026 scorer passed all five source panels, including repeated controls. The independent valuation audit recomputed 426 funding and scoring records from the raw captures, with zero discrepancies. The browser check covered all 62 rows in three seasons, light and dark themes and two widths. The existing regression suites returned 1,394 Python passes, four skips and 63 JavaScript passes. The new valuation scripts were checked through the full six-path replay and audit.

Use a fresh output directory for each replay. The source dashboard remains available in outputs/phase4-final.

~~~powershell
$python = '.\.venv\Scripts\python.exe'
& $python -m scripts.p4_consolidate outputs/phase4-review/recheck
& $python -m scripts.p4_valuation outputs/phase4-review/recheck/prices
& $python -m scripts.p4_price_audit outputs/phase4-review/recheck/prices
~~~

## Prospective comparison protocol

Before the first eligible opener, freeze the rules version, deadline, current market and each opening team. Carry the value draft and form control independently to measure the opening choice through the first common reset and over the season. For ridge ranking, use the same value opening and compare against form ordering. Record a paired same-state lineup comparison using the control chip alongside each full season trajectory. Keep the post-qualifying Final Fix decision separate. Log verified inactive sale values with the held asset identifier, and flag missing prices before scoring.

The primary endpoint is full-season net points after fees. Report the difference against each named control, plus same-state lineup gain and chip timing differences. Require complete price and lock evidence for a prospective win. Treat missing evidence as incomplete. This protocol is prepared for manual use at a future lock.
