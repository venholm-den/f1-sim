# Phase 2 | Fantasy decisions and prediction evidence

[Interactive replay](../outputs/phase2/report.html) · [Source UI](../portable_app/web/fantasy.js) · [Accuracy results](../outputs/phase2/accuracy/run1/report.json) · [Robustness results](../outputs/phase2/optimise/r2/results/annual.csv) · [Chip calendar](../outputs/phase2/optimise/calendar/results/annual.csv)

**Keep the current hybrid for evaluation and retain both Fantasy controls.** No candidate improved the 5,682 reconstruction. Spain contributed 67 of its 75 extra points over the joint control. Across the other 22 rounds the net advantage was eight points. Neither the scheduled runtime nor the live model was changed.

## Decision safety

Editing holdings, bank, free transfers, boost or budget immediately clears old comparison results and disables Save. Team drafts use the event, lock and team slot. Old unscoped drafts remain in local storage without automatic reuse. Changing the weekend clears scenario selections and session chip choices. Saved history remains separate.

The Workbench comparison checks the earlier of the quote expiry and the team lock. A late reply cannot supersede a newer request. If a refreshed comparison arrives during strategy planning, the planner also checks its evidence against that reply. On a new save, the Python bridge requires a fresh quote. The service checks the event's market capture and rows again, the latest starting team in the same slot and the time at the save boundary. A retry of an existing receipt still reports already saved. Expiry is response metadata, outside the receipt digest.

The service rechecks independent local files. A change in the small interval after the last check and before writing remains possible. Existing atomic publication and market checksums were retained. Chromium exercised the source page with a simulated API and table renderer. Native packaging and a real market refresh were outside this test.

## Prediction experiment

Compare the archived driver projections with a 50/50 blend using only a complete frozen FP3 projection for the same weekend and stage. Otherwise retain the archived prediction. Check event, identities, finite values, checksums and timestamps before comparing with completed weekend outcomes. Average the absolute errors across 22 drivers, then weight each eligible weekend equally.

| 2026 subset | Weekends | Hybrid MAE | Blend MAE |
|---|---:|---:|---:|
| Timed R17–22 | 6 | 10.850 | 11.222 |
| Sprint FP1 | 1 | 12.964 | 12.964 |
| Standard FP3 | 5 | 10.427 | 10.873 |
| Common FP3 evidence | 4 | 8.762 | 9.320 |

The blend improved Mexico City and Qatar, worsened the United States and São Paulo, and used the hybrid unchanged in Singapore and Las Vegas. Holding the archived five drivers fixed, both rankings picked Verstappen for the double boost in all six rounds. This diagnostic does not evaluate transfers or entire lineups under the blended forecast.

The frozen audit found four PRE, four FP2 and six FP3 standard stage-weekend records. Seven mismatched driver fields and two summaries without points were excluded. Bahrain and Abu Dhabi are supplemental FP3 driver evidence only. Fourteen observations across stages do not imply fourteen independent weekends. The stage populations differ, so comparing their aggregate errors directly would be misleading. Timing uses a local timestamp and a 15-minute pre-session proxy. There is no proof of the actual Fantasy deadline. This measures driver Fantasy points, not finishing position accuracy.

## Fantasy replay

Five distinct policies ran over 71 weekends each, in round order within 2024, 2025 and 2026. The archived controls reproduced exactly. The independent scorer checked the 23 rounds of 2026 for each policy. Older seasons use the project scorer.

| Policy | 2024 | 2025 | 2026 | Total |
|---|---:|---:|---:|---:|
| Joint control | 5,102 | 5,665 | 5,607 | 16,374 |
| Form benchmark | 5,074 | 5,665 | 5,682 | 16,421 |
| Bound race residuals | 5,074 | 5,665 | 5,682 | 16,421 |
| Bound race and qualifying residuals | 5,074 | 5,665 | 5,682 | 16,421 |
| Shrink distant chip opportunities | 4,955 | 5,391 | 5,682 | 16,028 |

The two bounded corrections limited historical market-relative outliers within each asset type. Each changed 16 fallback projections in 2026 without changing a decision. The horizon policy preserved next week's values and Final Fix, weighting more distant positive gains toward their chip median. It changed seven chip rounds in each earlier season, losing 119 and 274 points respectively. The 2026 team saw no gain. See [the replay caveats](audit-fantasy-2026.md) for price and availability limitations.

The [sensitivity analysis](../outputs/phase2/sensitivity.json) counts six wins, nine ties and eight losses for form against joint in 2026. Excluding 2026 leaves a 28-point loss. The [prior seven opening perturbations](../outputs/opening57/r1/summary.csv) span 5,327–5,640. That 313-point spread measures draft sensitivity only. It is not a confidence interval. All three seasons have been inspected repeatedly.

**Next evaluation.** Before the next lock, record both policy choices against the same team, eligible quote and forecast. Keep a record even when the picks agree. After settlement attribute differences to roster, boost, chip and transfer cost. Preserve PRE, FP2 and post-qualifying results separately. Keep post-qualifying Final Fix outside ordinary pre-lock choices.

## Reproduction

Run from the main checkout with new destination names. Prefer one replay at a time while large local models are loaded. The bounded replay parallelises three seasons. The calendar replay processes one season at a time after a concurrent run exhausted memory.

~~~powershell
$python = '.\.venv\Scripts\python.exe'
& $python -m scripts.phase2_accuracy outputs/phase2/accuracy/check
& $python -m scripts.robust_phase2 outputs/phase2/optimise/check
& $python -m scripts.robust_phase2 outputs/phase2/optimise/calendar-check --calendar
& $python -m scripts.phase2_sensitivity outputs/phase2/optimise/check/results outputs/phase2/accuracy/check/drivers.json
& $python -m pytest -q
node --test tests/*.test.cjs
~~~

The interactive report uses the original local artifacts under outputs/phase2. The [renderer](../outputs/phase2/render.py) can rebuild that report in place. Generated artifacts are local to this checkout.

## Verification and review

The final run passed [1,360 Python tests](../outputs/phase2/final-regression.txt) with four skips and seven warnings and [63 Node tests](../outputs/phase2/node.txt). The two accuracy runs produced byte-identical driver and report files. The bounded replay reproduced all 284 decision records. The report passed desktop and mobile Chromium checks across three seasons and four policy comparisons.

The [local review log](../outputs/phase2/local-reviews.csv) records six completed assignments and one Ollama timeout recovered on Gemma. Qwen4 suggested the sensitivity checks. [Claude review](../outputs/phase2/claude.md) identified the market change during a save. Independent inspection confirmed the existing receipt publication and market checksum safeguards. Review suggestions were checked against the source before integration.
