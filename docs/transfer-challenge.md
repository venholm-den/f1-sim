# Adaptive transfer experiments

No variant improved on the 5,418 target. The two-round proposal horizon tied 2026 but lost 164 points across 2024 and 2025. Boost changes tied in all three years. Preserve the original adaptive opening policy as a research reference.

| Policy | 2024 | 2025 | 2026 | Difference from 5,418 |
|---|---:|---:|---:|---:|
| Dynamic form | 4,706 | 4,772 | 5,359 | −59 |
| Adaptive opening | 4,683 | 5,189 | 5,418 | 0 |
| Adaptive boost for all proposals | 4,683 | 5,189 | 5,418 | 0 |
| Adaptive boost for holding only | 4,683 | 5,189 | 5,418 | 0 |
| Two-round proposals | 4,530 | 5,178 | 5,418 | 0 |
| One-round proposals | 4,665 | 5,178 | 5,390 | −28 |
| Two points per incoming asset | 4,689 | 5,078 | 5,275 | −143 |
| Mean opening gain | 4,635 | 5,259 | 5,264 | −154 |

Each trial changes a single ordinary transfer decision rule from [adaptive opening](dynamic-hybrid-2026.md). Boost variants use the highest adaptive driver forecast in the specified rosters before comparing each against holding. The two shorter horizons still compare the opening weekend alone. The two-point cost is a decision hurdle per incoming asset, with actual transfer penalties unchanged. Mean gain equally weights Direct and form in place of the lower gain.

Only rounds 17–22 had timed forecasts in 2026. In those six rounds the one-round trial trailed by six. Different holdings then cost another 22 at Abu Dhabi under the same form fallback. All years have been inspected. These are exploratory reconstructions with inherited market and timing assumptions.

Both reference paths matched the archived decisions exactly at all 71 rounds. The independent 2026 scoring audit checked all eight policies. The initial run used a scoped selector override and the original replay. The current script uses the new chooser callback, so those script hashes differ. A fresh run using this callback reproduced all 184 decisions for 2026 exactly. The earlier seasons were not repeated after the callback change.

```powershell
.\.venv\Scripts\python.exe -m scripts.transfer_challenge outputs/transfer_challenge/check
.\.venv\Scripts\python.exe -m pytest -q tests/test_transfer_challenge.py
```

[Annual scores](../outputs/transfer_challenge/r1/annual.csv) · [Event scores](../outputs/transfer_challenge/r1/events.csv)
