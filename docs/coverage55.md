# 2026 forecast coverage

The adaptive archive contains six timed rounds (17–22), thirteen stage-only rounds and four missing rounds. The other rounds retain their original labels. Two additional weekends have usable frozen driver projections. This raises the number of weekends with some forecast input from 6/23 (26%) to 8/23 (35%). It does not establish eight fully timed hybrid forecasts.

| Supplemental forecast | Created UTC | Proxy lock UTC | Drivers | Control | Half blend | Full proposal |
|---|---|---|---:|---:|---:|---:|
| R16 Bahrain FP3 | Oct 3 07:02:55 | Oct 3 07:45 | 22 | 270 | 270 | 270 |
| R23 Abu Dhabi FP3 | Dec 5 12:03:14 | Dec 5 13:45 | 22 | 325 | 325 | 325 |
| Season | | | | 5,432 | 5,432 | 5,432 |

The replay uses the latest eligible prospective summary in the main checkout's frozen app runs for standard weekends without timed inputs. It checks event identity, allowed stage, cutoff ordering, creation before qualifying minus 15 minutes, the summary checksum against its manifest, complete matching active driver codes and finite Fantasy points. It uses current archived round quotes and historical form for constructors. The driver proposal blends frozen points with form or uses frozen points alone. The adaptive opening selector can still choose a different proposal. It chose the form proposal on both weekends for the full variant. The post-qualifying Final Fix threshold includes the five-point buffer.

The control reproduced all 23 archived fix_buffer decisions after removing the policy name. All 69 policy-rounds passed the independent score audit. Every round score tied. No extra pre-lock points were recovered.

The Workbench detailed practice library lacks session status for rounds 1–16 and detailed practice for round 23. The main checkout's detailed 2026 practice archive covers only Australia FP1/FP2. The original paired replay excluded Australia for lack of a prior same-season team, Canada for incomplete FP1 identities, the Netherlands for missing holdings and Abu Dhabi for unavailable practice tables. Spain's frozen PRE forecast lacks Fantasy points. No stage-only practice was treated as timed. The [audit limitations](audit-fantasy-2026.md) still apply. Manifest timestamps are local and the proxy does not certify the actual lock.

Run from the main checkout with a fresh output directory.

```powershell
.\.venv\Scripts\python.exe -m scripts.coverage55 outputs/coverage55/check
.\.venv\Scripts\python.exe -m pytest -q tests/test_coverage55.py
```

[Round coverage and source hashes](../outputs/coverage55/r1/coverage.csv) · [Decisions](../outputs/coverage55/r1/replay.json)
