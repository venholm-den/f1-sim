# Pre-lock prediction experiments · 16 December 2026

**Retain the existing decision policy.** Collect the retirement challenger separately at FP2 and FP3. Require new weekends before considering a model change. No challenger was enabled.

## What changed before the experiments

- The forecast builder reads the normal source history and weather settings. Current source defaults use five races and five strategy years with forecast fallback enabled when session observations are missing. The older automated captures use two races and one strategy year. Historical replay settings remain separate.
- Sprint scoring applies the 2026 ten-point position-loss limit. Sprint and Grand Prix fastest laps are drawn using pace plus independent one-second normal noise among finishers, with no top-ten limit. That noise scale is an uncalibrated modelling assumption. Finish order and retirement draws are unchanged by the award draw.
- Estimated grids, timing proxies, verified qualifying and FIA starting positions have distinct provenance. New suites freeze eligible past official scores at forecast time. The verification and review paths exclude unverified Q comparators from promotion. Source changes require a new sealed suite before any live rollout.
- Workbench and the scorecard check market coverage and forecast time, keep the existing boost fixed for Keep, and separate boost-only from asset changes. Saved recommendations and common-cutoff replays are separate. Mexico fell back to FP2 on both paths for 177. The stale Abu Dhabi team remains visible separately. See [scorecard](../outputs/project_audit/20261216/phase1-scorecard-20261216164653/report.html).
- [Deadline collection](fantasy-deadline-automation.md) is implemented for a future release. The hourly schedule alone cannot cover the five-minute decision window reliably. No task or protected runtime was changed. The legacy practice fit is specific to 2026. Verify new season rules, lock and fit independently.

## Measured outcomes

[Per-event results](../outputs/phase_two/paired-20261216/paired_weekends.csv) · [Matched summary](../outputs/phase_two/paired-20261216/paired_summary.csv) · [Seed scores](../outputs/phase_two/paired-20261216/scores.csv) · [Protocol](../outputs/phase_two/paired-20261216/protocol.json)

The comparisons below use the scorecard's non-stale drafts. Each row uses the same eligible weekends as its control. Deltas are candidate minus control. Positive net points are good. Negative error and ranked probability score (RPS) changes are good.

| Experiment | Checkpoint | Drafts / race scores | Net points per draft | Driver points MAE change | Full RPS change | Threshold RPS change |
|---|---|---:|---:|---:|---:|---:|
| Retirement occurrence and distance | FP2 | 3 / 2 | +14.44 | −0.70 | −0.00920 | −0.00019 |
| Retirement occurrence and distance | FP3 | 3 / 3 | −6.22 | −0.78 | −0.00643 | +0.00296 |
| Sparse historical pace adjustment | FP2 | 3 / 2 | 0 | −0.03 | −0.00037 | +0.00002 |
| Sparse historical pace adjustment | FP3 | 3 / 3 | 0 | +0.003 | −0.00035 | approximately zero |
| Sampled grid with shared pace | FP2 | 3 / 2 | 0 | −0.06 | +0.00007 | +0.00016 |
| Sampled grid with shared pace | FP3 | 3 / 3 | 0 | −0.04 | +0.00023 | +0.00025 |
| Practice-informed grid with shared pace | FP2 | 1 / 1 | +41 | +0.63 | −0.00635 | −0.00337 |
| Practice-informed grid with shared pace | FP3 | 1 / 1 | 0 | −0.03 | +0.00167 | +0.00353 |

**Decision-time result.** At the latest eligible stage for each of the four non-stale drafts, the retirement model averaged 160.33 net points against 165 for fixed grid. The earlier FP2 gain therefore did not carry through to the final decision. On São Paulo FP2 alone the retirement model yielded 192, 192 and 138 points across seeds, against 138 in the control. Check lineup stability before relying on a small expected advantage.

**Race result.** Retirement Brier fell from 0.08453 to 0.07911 at FP2, and 0.09947 to 0.09065 at FP3. FP3 full RPS improved by about 5.4%, but threshold RPS worsened by 3.9% and top-ten Brier rose from 0.09902 to 0.10752. There are too few races for review. Mexico had a replacement-driver mismatch and was excluded from race metrics. Its original quoted assets still support a draft replay.

**Practice fit.** Only Qatar had eligible non-stale data for this arm. Combining the three experiments there yielded +42.33 at FP2 and zero at FP3. On the separate stale Abu Dhabi T2 example the combined model lost 17 and 25 points respectively. No reliable held-team performance estimate is available.

## Method and limitations

Eight original standard-weekend pre-lock feature snapshots from five rounds, three seeds (42, 123, 777), 5,000 draws per arm and seed, 144 scores and 720,000 simulated races. Arms are evaluated independently. Average seed results within each event and checkpoint. The same weekend can contribute to both FP2 and FP3. Only four weekends had non-stale prices. No Sprints or fresh validation events entered these numbers.

The fixed control uses the updated simulation code on original inputs and preserved pit-stop estimates. It reproduces all five primary net scores. This is a retrospective test, with the older two-race baseline embedded in those features. It does not validate the five-race source configuration. Historical retirement data came from checksum-checked desktop sessions strictly before each round. The data was reconstructed and its availability at each original cutoff is not certified. The market and outcome captures are pinned by the December scorecard. Earlier point estimates include the historical overtaking assumptions. Keep reconstructed studies out of prospective promotion.

The retirement arm uses the earlier 30 archived races for all-cause risk and a distance distribution. Each simulated retirement changes the ordering and classification used to calculate Fantasy points. The robust arm shrinks gaps from fewer than ten clean laps toward a teammate or field median and adjusts race and long-run pace together. The sampled arm varies the grid. The linked arm adds half a second of total race time for each place worse than that driver's mean sampled qualifying position. Practice uses archived practice-model mean positions instead of the fixed centres. Combined adds retirement and pace adjustments to practice. All three numerical assumptions are exploratory.

## Reproduction

Run from the main checkout. Supply an unused output directory. Neither script schedules jobs or submits teams.

~~~powershell
$Out = Join-Path 'outputs/phase_two' (Get-Date -Format 'yyyyMMdd-HHmmss')
.\.venv\Scripts\python.exe -m scripts.phase_two_prelock --workspace "$env:LOCALAPPDATA\RaceWorkbench" --simulations 5000 --output $Out
.\.venv\Scripts\python.exe -m scripts.phase_two_review $Out
~~~
