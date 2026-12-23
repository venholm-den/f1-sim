# Codex and Claude Fantasy replay · 2026

**5,432 points (+14, 0.26%)** from a single linked season with the adaptive opening policy and a five-point buffer on Final Fix. All 23 pre-lock lineups match the previous 5,418 benchmark. The gain came from one post-qualifying choice. Treat this as a candidate to test prospectively.

## The one decision that mattered

In Hungary, the original model predicted +14.16 for swapping boosted Leclerc to Hamilton. Its threshold was 12. Requiring 17 kept Leclerc and earned 208 instead of 194. All other rounds tied. The +5 and +10 rules both left Final Fix unused in all three years, exactly matching the policy that always declined it. These results cannot identify the best threshold.

| Strategy | 2024 | 2025 | 2026 | Three seasons |
|---|---:|---:|---:|---:|
| Adaptive opening control | 4,683 | 5,189 | 5,418 | 15,290 |
| Codex Final Fix +5 | 4,701 | 5,180 | 5,432 | 15,313 |
| Claude mild | 4,649 | 5,122 | 5,418 | 15,189 |
| Claude mild with +5 | 4,692 | 5,139 | 5,432 | 15,263 |
| Claude balanced | 4,746 | 5,314 | 5,147 | 15,207 |
| Claude aggressive | 4,729 | 5,314 | 5,002 | 15,045 |

**Recommendation.** Keep the original and +5 rules side by side for fresh, timestamped decisions. Log each eligible swap, its predicted advantage, and what both choices actually scored. The +5 rule gained 18 in 2024, lost 9 in 2025 and gained 14 in 2026. The prior [two-week consensus](dynamic-hybrid-2026.md) still leads on three-season total at 15,635.

## How the comparison worked

Claude Code received a description of the planner with tools disabled. It proposed three parameter sets before scoring. Codex implemented all three and crossed them with the five-point buffer. For a future gain G at horizon h, the adjusted gain is max(0, G × decay^h × (1 + sprint premium) − penalty × √h). Current opportunities and Final Fix gains stay unchanged. Adjustments stop when remaining weekends are no more than unused chips. The exact parameters are in [the runner](../scripts/claude_calendar.py).

Claude suggested looking at the lowest annual score too. Balanced led its three unbuffered variants by that measure (4,746), while mild led them in 2026. Mild moved Autopilot from round 12 to round 6 with no net gain. Both stronger discounts moved No Negative from round 21 to round 1 and swapped the order of Limitless and Triple Boost. Multiple squad decisions changed afterward.

Codex also tested [five Final Fix rules](fix-challenge.md) and [six transfer variants](transfer-challenge.md). Each family reproduced the archived control. Across 18 policies including control, the comparison checked state continuity across 71 rounds and independently rescored all 414 decisions for 2026. The Final Fix rerun matched the original experiment on all 426 records. No live settings changed.

Only rounds 17–22 had timed forecasts. The other rounds used form. No challenger gained points in aggregate over those six timed weekends. Hungary was already known to have cost points before this screen, and these seasons have been inspected repeatedly. The [audit limitations](audit-fantasy-2026.md) apply, including assumptions about price availability and Final Fix timing.

## Reproduce with fresh folders

From the main project root with the archived inputs available, run these commands in PowerShell.

```powershell
.\.venv\Scripts\python.exe -m scripts.claude_calendar outputs/claude_calendar/check
.\.venv\Scripts\python.exe -m scripts.fix_challenge outputs/fix_challenge/check
.\.venv\Scripts\python.exe -m scripts.transfer_challenge outputs/transfer_challenge/check
.\.venv\Scripts\python.exe -m scripts.swarm_comparison outputs/swarm_comparison/check outputs/claude_calendar/check outputs/fix_challenge/check outputs/transfer_challenge/check
```

[All 18 scores](../outputs/swarm_comparison/r1/annual.csv) · [Every round](../outputs/swarm_comparison/r1/events.csv) · [Chip timing](../outputs/swarm_comparison/r1/chip_rounds.csv) · [Lineups and scoring](../outputs/swarm_comparison/r1/lineups.csv)
