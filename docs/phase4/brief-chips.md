# Chip planner brief (data only)
F1 Fantasy replay. Chips, one use each, one per weekend: wildcard (unlimited transfers, team kept),
limitless (unlimited transfers, team restored next week), triple boost (3x on one driver), no negative,
autopilot (2x on top scorer), final fix (one driver swap after qualifying, before the race).
Planner: dynamic program over this week's chip gains plus future gains estimated at today's prices for
a fixed reference team; one chip per weekend. Final Fix is used only if a post-qualifying swap's expected
gain exceeds hurdle + 5, where hurdle = value of keeping it (a flat 12 points while weekends remain).
On the 5,711-point path Final Fix was never used in 2025 or 2026; wildcard counts only one week of gain.
Task, at most 200 words, plain text: propose 4 untuned planner changes (one line rule, one line risk)
covering multi-week chip value, uncertainty-adjusted reserves, Final Fix thresholds, and wildcard team
value growth. Then one check that the Final Fix decision used only information available after qualifying.
