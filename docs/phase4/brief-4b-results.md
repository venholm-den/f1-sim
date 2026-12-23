# Phase 4B results (data only). Net points 2024/2025/2026; control local_yield 5074/5665/5711.
Arms change only untimed post-opening weekends (2026: 16, 2025: 3, 2024: 2); later rounds differ via carried team state.
ridge_rank (ridge ordering, form magnitudes) 4982/5471/5885. ridge 5074/5471/5626. eb_shrink 5091/5343/5589.
downside 5074/5728/5392. team_sum (constructor from drivers) 5074/5519/5384. risk_combo 5074/5567/5553.
boost_q25 -16 (one change), boost_median -91 (one change). transfer_margin identical (never fired: no paid transfers).
transfer_gate 5074/5758/5226. null_hold 5111/5501/5008. permuted projections ~3,000 in 2026.
ridge_rank 2026: +116 in round 4 (Limitless played round 4 not 5); excluding it +58, 9 wins 7 losses.
2025: 7 wins 13 losses (-194). Round bootstrap 2026 95% CI [-152, +554]; 2024-26 [-639, +435].
Prediction (21 weekends): driver MAE ridge 10.72, ridge_rank 11.04, control 11.20; Spearman 0.596 vs 0.582;
lineup regret vs hindsight optimum: ridge_rank 84.5, team_sum 86.9, ridge 91.4, control 93.1, downside 96.1.
Draft conclusions: ranking matters more than MAE (same order, different magnitudes: ridge -85, ridge_rank +174),
but ridge_rank's 2026 gain is not robust (fails 2024/2025, CI spans zero, one chip-timing round). Downside, shrink
and team-sum lose despite similar or better metrics. Restricting transfers loses heavily. Keep 5,711.
