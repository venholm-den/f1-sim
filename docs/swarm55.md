# 2026 Fantasy replay · 5,607 points

**107 above target and 175 above the 5,432 control.** The best three-year candidate combines the plain empirical Bayes opening draft with joint adaptive model weighting on the six timed weekends. Its 2026 roster and points exactly matched the simpler plain draft, so all the extra benefit of joint weighting over that draft came in 2024 and 2025.

| Strategy | 2024 | 2025 | 2026 | Total |
|---|---:|---:|---:|---:|
| Previous control | 4,701 | 5,180 | 5,432 | 15,313 |
| Opening draft only | 4,706 | 5,559 | 5,607 | 15,872 |
| Joint weighting only | 4,734 | 5,324 | 5,432 | 15,490 |
| Opening draft and joint weighting | 5,102 | 5,665 | 5,607 | 16,374 |
| Both with supplemental drivers | 5,102 | 5,665 | 5,535 | 16,302 |

**Recommendation.** Record the combined strategy, the plain draft and the control in parallel before future locks. Keep the live defaults unchanged. The combined strategy was chosen after reviewing the component scores.

## Why the opening draft helped

The standard model uses the current price, the last three rounds in the current season, and the previous visit to the same event. At the opener there are no current-season results. Claude proposed estimating a price-to-points relationship separately for drivers and constructors, then pulling the estimate toward each asset’s own history. Codex tested restricting that change to the first draft. The same adaptive hybrid, dynamic chip calendar and five-point Final Fix buffer apply after that.

The plain draft picked ALO, BEA, LAW, OCO and VER with Verstappen boosted, plus McLaren and Williams. It spent 99.8m. Australia scored 159 instead of 69. The linked roster and chip path added 85 more over the remaining 22 rounds. Triple Boost moved to China, Wildcard to Japan, Limitless to Canada, Autopilot to round 14 and No Negative to Singapore. Final Fix went unused.

| Opening asset mean absolute error | 2024 | 2025 | 2026 |
|---|---:|---:|---:|
| Drivers, standard | 8.41 | 17.88 | 13.23 |
| Drivers, plain draft | 5.48 | 15.33 | 12.17 |
| Constructors, standard | 16.11 | 19.99 | 27.06 |
| Constructors, plain draft | 9.94 | 15.10 | 22.98 |

Claude recommended checking forecast quality separately from team points. The plain model lowered average absolute errors and improved rank correlations for both asset groups across all three opening weekends. Its 2026 non-timed weekends averaged 235.8 points with sample standard deviation 65.1, versus 227.8 and 79.8 under control. Applying the same method on all fallback rounds scored 5,383.

## Evidence limits

The archived market capture supplies historical active flags and prices. Their availability at each real lock cannot be independently established. The 2026 scoring audit checks budgets, multipliers, fees, chips and squad continuity against captured results. Earlier seasons use the project settlement code. These are retrospective experiments on previously inspected years. Three season openers are too few to establish an enduring advantage.

The empirical Bayes variants use historical sprint weekend totals normalized by asset class. The decay weights use their sum as the prior information measure, so the amount of shrinkage is a modelling choice. The robust variant clips extreme scores and reweights price regression residuals. The two-stage version separates prior and current seasons. These choices and every parameter are in [eb55.py](../scripts/eb55.py).

## Three workstreams

- [Coverage](coverage55.md) found complete driver forecasts for Bahrain and Abu Dhabi before the proxy cutoff. They lack constructor forecasts. Using form for constructors takes coverage to eight of 23 weekends with at least driver evidence. Only six have the original timed hybrid. The two additional forecasts tied the control on their own and cost the combined strategy 72 points.
- [Joint weighting](weight55.md) combines recency, venue history and individual asset performance using only earlier observations. Alone, it earned 17 on timed rounds and lost 17 on the inherited squad at the finale.
- [Rolling portfolio optimisation](portfolio55.md) valued price gains and transfer flexibility. Its best 2026 score was 5,322. Claude Code wrote three additional risk policies to test worst-quartile scores and team concentration. The best reached 5,277. None was used in the winner.

## Verification and reproducibility

[Annual results](../outputs/swarm55/r1/results/annual.csv) · [Round scores](../outputs/swarm55/r1/results/events.csv) · [529 audited lineup records](../outputs/swarm55/r1/results/lineups.csv) · [Opening errors](../outputs/swarm55/r1/results/opening.csv)

The comparison validates the archived control against all six experiment families, rechecks the supplemental manifests and recomputes the 2026 ledger for all 23 strategies. The two coverage-only experiments were run solely for 2026. Starting with the local pinned inputs, each module below accepts a fresh destination directory. The evaluator reads the existing r1 runs.

```powershell
foreach ($family in 'draft55','eb55','portfolio55','weight55','coverage55','combined55') {
    .\.venv\Scripts\python.exe -m "scripts.$family" "outputs/$family/check"
}
.\.venv\Scripts\python.exe -m scripts.evaluate55 outputs/swarm55/check
```

Claude Code provided the empirical Bayes design, the [risk strategy](../scripts/claude_risk55.py), [risk tests](../tests/test_claude_risk55.py) and two reviews. The [draft review](../outputs/swarm55/r1/claude-review/answer.md) and test job reported claude-opus-5-5. Earlier jobs were text-only with no recorded model ID. Run [watch_claude.ps1](../scripts/watch_claude.ps1) for local status of jobs launched through the tracked wrapper under outputs/swarm55. Token counts are reported output tokens, not account quota.
