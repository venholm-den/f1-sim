# Independent 2026 Fantasy replay audit

The 23-round ledger from `outputs/hybrid_dynamic/r2/replay.json` reconciles to **5,362 for consensus_3** and **5,359 for dynamic**. These scores use the project's replay conventions and archived Fantasy Tools data. They are retrospective.

| Interval | Consensus | Dynamic | Difference |
|---|---:|---:|---:|
| R1–16, shared baseline | 3,534 | 3,534 | 0 |
| R17–22, timed hybrid available | 1,502 | 1,524 | −22 |
| R23, form fallback | 326 | 301 | +25 |
| Season | 5,362 | 5,359 | +3 |

Both teams paid 10 points in Monaco and lost 14 points from the boosted Final Fix in Hungary. The No Negative chip moved from São Paulo to Las Vegas. At those respective locks the chip added 30 and 37 points to the chosen rosters, holding selections fixed.

The entire 25-point advantage in Abu Dhabi came from BEA (11) and CAM (10) versus ALO (9) and BOR (−13). The two paths entered the fallback round with different squads. Consensus had three free transfers and 0.9m banked, dynamic had two and 0.3m. The three-point season lead depends on the carried state and is weak evidence of a forecasting advantage.

## Reproduce

Run from the main checkout with a fresh destination. The command refuses to overwrite existing CSVs.

```powershell
.\.venv\Scripts\python.exe -m scripts.audit_fantasy_2026 outputs/hybrid_dynamic/r2/replay.json consensus_3 outputs/audit_fantasy_2026/check/consensus_3.csv
.\.venv\Scripts\python.exe -m scripts.audit_fantasy_2026 outputs/hybrid_dynamic/r2/replay.json dynamic outputs/audit_fantasy_2026/check/dynamic.csv
.\.venv\Scripts\python.exe -m pytest -q tests/test_audit_fantasy_2026.py
```

The scorer reads a pinned 2026 capture directly. It checks opening and closing state, roster eligibility, chip reuse, transfers, prices, bank, multipliers, Limitless restoration, session sums, Final Fix race-only replacement and net scores. The base column includes any No Negative protection. Bonus covers the normal or automatic multiplier and the extra triple boost. Final Fix includes any displaced boost in its delta.

## Timing limits

Inspection of `hybrid_dynamic.replay` and `joint_replay.estimates` shows pre-lock plans use the current quote, previous outcomes, schedule and timed forecasts. Future prices are projections. The Final Fix stage uses qualifying points, historical race points and prices. Race outcomes enter settlement after these choices. Labels for direct and equal selections must be timed in the audit.

The ledger cannot establish when source prices or active flags were available, certify upstream feature timestamps, or establish the actual qualifying end. Final Fix assumes qualifying start plus two hours, sprint start plus one hour where relevant, and a decision one hour before the race. Testing several policies on this season also introduces selection bias. Use fresh locked decisions to measure future performance.
