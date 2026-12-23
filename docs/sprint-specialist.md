# Sprint Fantasy specialist

Keep the held team as the Sprint default. The challenger beat direct on the 12 timed weekends, but seven wins against Keep leave a wide range of plausible average gains. Freeze this specification for future testing. No live model or scheduler changes.

## Timed results

Each row uses the same previous-round synthetic team, archived market, boosts and fees. Keep averaged 198.00 points. Intervals are paired weekend bootstrap percentiles, 10,000 draws with NumPy seed 20261218.

| Policy | Direct net | Specialist net | Specialist vs direct (95%) | Specialist vs Keep (95%) |
|---|---:|---:|---:|---:|
| Free transfers | 186.75 | 206.92 | +20.17 (+2.50 to +39.17) | +8.92 (−13.84 to +29.25) |
| Paid allowed | 194.00 | 210.00 | +16.00 (+1.25 to +30.84) | +12.00 (−13.25 to +37.67) |
| Fresh draft | 195.25 | 216.33 | +21.08 (+2.42 to +42.50) | Separate budget |

Mean absolute error improved from 11.66 to 11.22 per driver and 17.20 to 16.74 per constructor, weighting weekends equally.

## Why direct lost

Mean signed points against Keep. Selection counts each incoming asset once and subtracts each outgoing asset once. Boost counts the extra multiplier share. The Sprint column shows the Sprint session portion already included in selection and boost.

| Model and policy | Driver selection | Constructor selection | Boost | Fees | Net | Sprint portion |
|---|---:|---:|---:|---:|---:|---:|
| Direct free | −5.58 | +1.92 | −7.58 | 0 | −11.25 | −7.08 |
| Direct paid allowed | −7.83 | +12.25 | −7.58 | −0.83 | −4.00 | −7.33 |
| Specialist free | +6.67 | +0.75 | +1.50 | 0 | +8.92 | −2.42 |
| Specialist paid allowed | +7.75 | +3.58 | +1.50 | −0.83 | +12.00 | −2.58 |

Direct projected +16.79 from paid-allowed selection and realised +4.42. In Austin 2025 it swapped RED for MCL (−70) and BEA for GAS (−11). A single weekend cost 81 points, including 72 from the Sprint. Boost switches in Qatar 2024 and Belgium 2025 cost another 54 and 35 points. Fees totalled just 10 across 12 weekends. The specialist still lost points in the Sprint session itself. Its weekend gains came elsewhere.

## Stage-only sensitivity

Three FP1 weekends lack independently verified timing. Excluded from every timed estimate above. Keep averaged 227.67. Specialist free gained 3.33 versus Keep (−20 to +32), paid allowed gained 7.67 (−20 to +45) and only one paid-allowed weekend beat Keep. Direct lost 40.00 and 26.67 respectively. Specialist paid allowed beat direct by 34.33 (−7 to +90). Driver error fell from 14.98 to 14.36 while constructor error rose from 22.44 to 22.71.

## Reproduction

~~~powershell
.\.venv\Scripts\python.exe -m scripts.sprint_specialist outputs/sprint_specialist/new-study
.\.venv\Scripts\python.exe -m pytest -q tests/test_sprint_specialist.py tests/test_direct_fantasy.py
~~~

The script verifies the [direct replay](direct-fantasy.md) forecast checksum, archived market metadata and reproduced direct scores. It takes two parts direct plus one part of the existing one-round form forecast. For each asset ID, average price, the last three same-season rounds and last season's matching event using results excluding Sprint points. Add the mean of price divided by four and up to three previous Sprint scores. Earlier market history starts in 2023. Current results enter scoring only after selection. The timed sample includes 11 SQ and one FP1 checkpoint against reconstructed lock proxies. Price and active status are retrospective. Past results can include corrections. Prior inspection, shared seasons and small samples limit inference even when intervals exclude zero.

[Summary](../outputs/sprint_specialist/r1/summary.csv) · [Decisions](../outputs/sprint_specialist/r1/decisions.csv) · [Changed assets](../outputs/sprint_specialist/r1/changes.csv) · [Errors](../outputs/sprint_specialist/r1/mae.csv) · [Protocol](../outputs/sprint_specialist/r1/protocol.json)
