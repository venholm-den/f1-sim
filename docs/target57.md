# 2026 Fantasy replay · 5,682 points

The strongest of twelve challengers added 75 points to the 5,607 control. It finished 18 below 5,700. The same policy lost 28 points in 2024 and tied in 2025, for a three-season gain of 47.

| Best in each family | 2024 | 2025 | 2026 | Three seasons |
|---|---:|---:|---:|---:|
| Existing draft and joint weights | 5,102 | 5,665 | 5,607 | 16,374 |
| Form correction by asset | 5,074 | 5,665 | 5,682 | 16,421 |
| Boost selection | 5,102 | 5,665 | 5,607 | 16,374 |
| Shrinking future chip gains | 5,081 | 5,567 | 5,605 | 16,253 |
| Transfers under projection uncertainty | 5,074 | 5,501 | 5,558 | 16,133 |

Claude Code (claude-opus-5-5) wrote the four model families. Codex integrated them, removed duplicate sprint adjustment in the boost selector, and compared each against the same archived control. The [winning policy](../scripts/cc57_form.py) adjusts fallback projections after the draft by how much drivers and constructors have previously exceeded or missed expectations based on their share of market prices. It weights the asset's own history at 75% and the team at 25%, halves the adjustment and caps it at four points per asset.

The advantage was 79 through Bahrain. The six timed weekends added 18 through the different inherited squad. Abu Dhabi cost 22. The strategy changes the fallback forecasts only. The standard [timing and market caveats](audit-fantasy-2026.md) apply.

## How sensitive is the benchmark?

The [opening squad check](../outputs/opening57/r1/summary.csv) excluded each original asset from the draft in turn, then restored eligibility. The seven 2026 exclusions yielded five different starting squads and season scores from 5,327 to 5,640. These perturbations test sensitivity only. They do not qualify as independently selected strategies. Excluding Verstappen improved opening points by 12 but cost 292 later.

The [audit](../scripts/audit57.py) checked 71 linked rounds per strategy and independently recalculated all 299 strategy-rounds in 2026. Earlier seasons use the normal project scorer. The results are retrospective and all three seasons have been inspected repeatedly. Keep both the previous benchmark and the new challenger for prospective evaluation. No production or scheduled runtime changes were made.

[All scores](../outputs/target57/results/annual.csv) · [Round comparison](../outputs/target57/results/events.csv) · [Audited lineups](../outputs/target57/results/lineups.csv)

## Reproduce in new output directories

```powershell
foreach ($family in 'form','boost','calendar','move') {
    .\.venv\Scripts\python.exe -m scripts.challenge57 $family "outputs/target57/check/$family"
}
.\.venv\Scripts\python.exe -m scripts.audit57 outputs/target57/check/results outputs/target57/check/boost outputs/target57/check/calendar outputs/target57/check/form outputs/target57/check/move
.\.venv\Scripts\python.exe -m scripts.opening57 outputs/opening57/check
```
