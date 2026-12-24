# Pre-lock accuracy: practice grid blend (`practice_blend_v1`)

Before the Fantasy lock (qualifying start on standard weekends; the Sprint
start in 2026) the race forecast has to guess the starting grid. This study
finds that guess was the weakest part of the pre-lock forecast and replaces it.
The candidate is **off by default**; turning it on is a promotion decision.

## What changes

- **Grid.** The established pre-qualifying grid ranks drivers by the latest
  practice session's long-run style pace. `src/practice_grid_blend.py` ranks
  them by one-lap evidence instead: each driver's best valid lap in every
  completed practice session (FP1 0.5, FP2 1, FP3 3, Sprint Qualifying 3), as a
  % gap to the session best, capped at 5%, averaged with the driver's % gap to
  pole in the last five qualifying sessions (weight 3, decaying 0.8 per race,
  30% pooled towards the team's best car). Weights were picked on 2022–2024
  qualifying and checked on 2025–2026.
- **Grid weight.** With that grid the simulation leans on starting position:
  `grid_loss_multiplier` 9 instead of 1.65, and the grid is sampled around the
  estimate (`estimated_grid_v1`). A stronger grid weight with the established
  grid made forecasts *worse* (below), so the two only work together.
- Turn on with `"prelock_grid_model": "practice_blend_v1"` in the run config's
  `model` section (aggregate engine only). Q and later forecasts are untouched:
  the candidate only re-ranks an estimated grid. Each run writes
  `prelock_grid.json` with the grid and the sessions used.

## Replay

`python -m scripts.prelock_accuracy_study --workspace <RaceWorkbench> --output <new folder>`

Every 2024–2026 weekend in the archive, from the sessions finished 15 minutes
before the lock (FP3, else FP2; FP1 on Sprint weekends, plus Sprint
Qualifying in the `_sq` arms). Five earlier races for pace, 1,000 sims × seeds
42/123/777. 48 standard and 17 Sprint weekends scored; skipped: Baku 2024
(roster), Japan and Miami 2025 (no timed practice), Spain 2025 (coverage),
Mexico and Abu Dhabi 2026 (results-only archive). Fantasy is scored against
the f1fantasytools archive of real points (Sprint points removed, since the
forecast is the Grand Prix only). The lineup is a fresh $100m team with the
2× boost, picked on expected points each weekend with that round's prices.

### Standard weekends (48)

| Arm | Grid error (places) | Finish MAE | Loss | Win Brier | Podium Brier | Fantasy driver MAE | Lineup points |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Control (established) | 4.15 | 3.824 | 4.010 | 0.039 | 0.087 | 11.32 | 146.0 |
| Control, grid weight 6 | 4.15 | 3.807 | 4.001 | 0.039 | 0.090 | 10.69 | 172.1 |
| Control, grid weight 12 | 4.15 | 3.998 | 4.220 | 0.040 | 0.101 | 10.83 | 168.1 |
| Recent Q (earlier study) | 3.32 | 3.775 | 3.958 | 0.039 | 0.087 | 11.22 | 161.9 |
| Blend, grid weight 1.65 | 2.77 | 3.735 | 3.915 | 0.039 | 0.087 | 11.18 | 158.3 |
| Blend, grid weight 6 | 2.77 | 3.475 | 3.643 | 0.037 | 0.082 | 10.35 | 175.6 |
| **Blend, sampled, grid weight 9** | **2.77** | **3.420** | **3.586** | **0.037** | **0.081** | **10.08** | **178.5** |
| Blend, sampled, grid weight 12 | 2.77 | 3.386 | 3.553 | 0.036 | 0.080 | 9.97 | 179.7 |

Hindsight-best lineup: 266.6. Lower is better except lineup points.

Paired against control, 10,000 weekend bootstrap draws (seed 20261224):

| Metric | All 48 | 2025–26 only (31, weights not fitted here) |
| --- | --- | --- |
| Finish MAE | −0.40 (−0.50 to −0.31), better in 92% | −0.38 (−0.49 to −0.26) |
| Loss | −0.42 (−0.52 to −0.32) | −0.40 (−0.51 to −0.27) |
| Podium Brier | −0.007 (−0.012 to −0.002) | −0.008 (−0.014 to −0.001) |
| Fantasy driver MAE | −1.23 (−1.51 to −0.98) | −1.11 (−1.49 to −0.77) |
| Lineup points per race | +32.5 (+19.0 to +46.8) | +31.1 (+13.1 to +50.2) |

Every season improves on its own (finish MAE 2024 3.74→3.30, 2025 4.20→3.86,
2026 3.52→3.10).

### Sprint weekends (17, GP forecast only)

| Arm | Grid error | Finish MAE | Loss | Win Brier | Fantasy driver MAE | Lineup points |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Control | 5.65 | 4.361 | 4.584 | 0.046 | 11.85 | 138.6 |
| Blend (FP1 + prior Q), sampled, weight 9 | 3.14 | 3.957 | 4.166 | 0.048 | 11.01 | 155.6 |
| Blend with SQ, weight 9 | 2.71 | 3.891 | 4.098 | 0.047 | 10.91 | 160.6 |

Finish and Fantasy errors improve clearly; lineup gains (+17 and +22) are
inside the noise for 17 weekends, and win Brier is flat to slightly worse. The
live Sprint forecast passes only FP1 laps to the GP grid, so it gets the
"FP1 + prior Q" row.

## Also checked, not adopted

- **Rescaling expected Fantasy points.** Real points regress on the blended
  xPts with slope 0.91; fitting a slope, or adding price, on 2024–25 made
  2026 MAE worse (10.99 raw, 11.28 rescaled, 11.08 with price).
- **A boosted-tree grid model** on the same features was worse than the
  weighted blend in every season (2025: 3.81 vs 3.07 places).

## Limits

- The replay control matches the live pre-lock path in grid and engine but
  uses five baseline races (live: ten) and the legacy retirement model (live:
  `season_grid_dnf_v1`). Both apply equally to every arm.
- These races were already used by earlier studies; 2024 qualifying informed
  the blend weights. Real proof needs prospective frozen forecasts.
- The lineup score ignores transfers, chips and budget growth; it measures
  how well expected points rank assets, not a season result.

## Related fix: late substitutes in the Fantasy market

In Mexico 2026 Hirakawa replaced Ocon from FP3 on, but the game listed
Hirakawa only after qualifying. The FP3 forecast (correctly with HIR) failed
the market check, so every pick fell back to the FP2 forecast, which still
had Ocon as a normal driver. `market_assets` now matches a one-for-one
same-team swap: the substitute is left out (he can't be bought) and the
listed driver is priced at the non-start penalties (−25 in 2026, which is
what Ocon scored), so the later forecast is used and nobody is told to keep
or buy a driver who isn't racing.
