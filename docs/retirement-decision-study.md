# Retirement risk and pre-lock Fantasy decisions

**Keep the existing policy.** The grid-band challenger regained 4.67 points per draft versus the previous retirement model at each weekend's latest eligible forecast. Its 165-point average tied the control and its probability scores were mixed.

[Summary](../outputs/retirement_decisions/20261216-r1/summary.csv) · [Decision attribution](../outputs/retirement_decisions/20261216-r1/decisions.csv) · [Inputs and hashes](../outputs/retirement_decisions/20261216-r1/protocol.json)

## Why FP3 lost points

The historical retirement model improved driver points MAE from 11.06 to 10.28. Two choices accounted for the entire FP3 loss.

- In the US, all seeds moved the 2× pick from HAD to LAW for an expected margin of just 0.52–0.55 points. That cost eight actual points on an otherwise unchanged roster.
- In São Paulo, two seeds switched RBR to RBS and changed two drivers. The switch cost 46 constructor points, recovering 29 driver points and one boost point. The retirement model preferred this team by 1.40–3.14 projected points. Expected penalties moved the margin by 3.42–4.58 points and expected finishing points by another 4.47–4.85.
- Qatar's FP3 choices stayed the same. Across three FP3 weekends the average impact was +6.44 driver points, −10.22 constructor points and −2.44 boost points. FP2 had the opposite pattern. Two São Paulo seeds gained 77 constructor points each, giving up 22 driver points and one boost point per seed. One Qatar seed gained 22 net points. No FP2 gains were available at the final decision checkpoint on those weekends because both had FP3.

## Matched diagnostic

| Stage | Candidate | Net draft delta | Driver MAE | DNF Brier | Full RPS | Threshold RPS |
|---|---|---:|---:|---:|---:|---:|
| FP2 | Fixed | 0 | 12.13 | .08453 | .13515 | .09807 |
| FP2 | Retirement | +14.44 | 11.42 | .07911 | .12595 | .09788 |
| FP2 | Partial pooling | 0 | 11.49 | .08541 | .13058 | .09973 |
| FP2 | Grid bands | +12.67 | 11.32 | .08663 | .12872 | .09856 |
| FP3 | Fixed | 0 | 11.06 | .09947 | .11861 | .07601 |
| FP3 | Retirement | −6.22 | 10.28 | .09065 | .11217 | .07897 |
| FP3 | Partial pooling | −1.78 | 10.40 | .09479 | .11473 | .08020 |
| FP3 | Grid bands | 0 | 10.17 | .09255 | .11206 | .07896 |

The grid-band model retains half the all-cause model's driver-level deviations from field risk. It then uses earlier retirement rates by starting third, shrunk toward the historical field rate with 50 pseudo-starters per group. Differences are centred and scaled by the current stage's estimated grid confidence. The current event's actual starting order never enters the model. The same assumptions apply to both stages to avoid fitting separate weights on three weekends. All retirement candidates use earlier retirement distances for classification.

The sample covers four distinct non-stale 2026 drafts, three FP2 checkpoints and three FP3 checkpoints. Mexico counts for Fantasy only due to a race roster mismatch. The stale Abu Dhabi plan, Sprints and held teams are excluded. Each candidate uses 5,000 simulations with each of three seeds. The comparison averages seeds before events. Historical sessions are ordered strictly before each target but were reconstructed, so these are inspected diagnostics. The raw shifts are computed by pricing both lineups under each forecast and subtracting the original margin from the new margin for each component. They are projected changes, separate from actual score differences.

## Reproduce

From the main checkout the following creates a new output directory.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.retirement_decision_study --workspace "$env:LOCALAPPDATA\RaceWorkbench"
~~~

The script reads local evidence only and has no activation path. It preserves the earlier scorecard's common pre-lock cutoff and market, and requires 30 earlier race sessions. The selected shrinkage, field bands and pseudo-starter count are exploratory. Future validation needs fresh held-team decisions and separate stage metrics.
