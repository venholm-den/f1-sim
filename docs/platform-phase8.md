# Phase 8 • 20 December 2026

**The cash reserve cleared 6,000 under every tested sale price.** It scored 6,101 with retrospective rosters and 6,123 when restricted to shared drivers at round 19. Five of eleven strategies passed both tests. None of those five preserved the value draft score in both prior seasons. Keep the reserve as a prospective challenger. Prefer the simpler rule because Gemma's additional boost logic tied it.

[Interactive comparison](../outputs/phase8/r3/dashboard.html) · [Full leaderboard](../outputs/phase8/r3/leaderboard.csv) · [Shared drivers](../outputs/phase8/r3/common.csv)

| Strategy | Original | Archive | Continuity | Shared driver minimum |
|---|---:|---:|---:|---:|
| Phase 7 fixed | 6,101 | 5,925 | 5,925 | 5,991 |
| Cash reserve | 6,101 | 6,101 | 6,101 | 6,123 |
| Reserve + Gemma boost | 6,101 | 6,101 | 6,101 | 6,123 |
| Reserve + median boost | 6,089 | 6,089 | 6,089 | 6,111 |
| Forecast error selector | 6,089 | 6,089 | 6,089 | 6,111 |
| Claude floor + median | 6,083 | 6,015 | 6,015 | 6,047 |

Strategies ranked by lowest 2026 score, then lowest three-year total under a single pricing scenario. The reserve improved the Phase 7 minimum by 176, while matching the original-price record. It scored 4,982 and 5,394 in 2024 and 2025, down 92 and 271 against the original value draft. The rank selector had the highest minimum aggregate at 16,503, seven ahead of value draft plus flexibility.

## What changed

[Cash ledger](../outputs/phase8/r3/verified.csv) · [Official quote evidence](../outputs/phase8/prices.md) · [Driver availability](../outputs/phase8/r3/availability.csv) · [Local reviews](../outputs/phase8/reviews.csv) · [Claude proposal](../outputs/phase8/claude.md)

- Qwen4 suggested budgeting at the lower valuation. The reserve strategy plans with the lower of the scenario sale quote and the last active price. It keeps any excess in the actual bank but out of subsequent transfer decisions. Limitless restores the old holdings and realizes no sale. On the retrospective 2026 path, the higher quotes set aside $0.6M at round 12 and another $0.6M at round 20. This explains the identical scores across prices. The three paths are correlated.
- Claude's alternative caps spending at the last active price minus the magnitude of the prior change or the available sale quote, whichever is lower. Surplus becomes spendable at the next lock. With the median DRS overlay its minimum was 6,015 on retrospective rosters.
- Adding the Phase 7 median boost to the full-budget fixed strategy lowered its minimum from 5,925 to 5,913. With the reserve, median scored 6,089 and Gemma's 60% median blend scored 6,101. No independent benefit from Gemma was established.
- Both selectors use only completed non-opening fallback weekends. The slot-weighted forecast error selector uses reciprocal recency weights and halves prior-season influence per year. It chose Ridge pace every time and duplicated reserve plus median. The top-five and top-two rank selector chose value on 15 of 16 applicable 2026 weekends. Its 2026 minimum was 5,801. The 2024 and 2025 histories offer only two and three informative rounds.
- Only six 2026 hybrid forecasts had timed evidence. Thirteen used stage-only information and four had missing coverage. The reconstructed price and roster comparisons are retrospective, with no untouched season. No candidate was activated.

## Evidence limits

Across 71 weekends we found six with matching pre-lock official driver captures. The cutoff proxy is 15 minutes before Sprint or qualifying. Eight captures listed HIR inactive at $6.6M in round 20. HAD's $14.5M round 12 retrospective listing lacked a matching pre-lock capture. Neither listing proves a completed sale. Archive and continuity prices agreed for 18 of 19 inactive transitions.

Round 19 had a roster conflict. The latest eligible official snapshot still listed OCO while the retrospective active roster included HIR. The shared-driver test removes HIR from the round 19 pre-lock choices and post-qualifying Final Fix pool, then replans the remaining weekends. OCO is excluded because no matching retrospective projection and settlement are available. This is a sensitivity check, not a reconstruction of the exact lock. All decisions before round 19 must match.

## Reproduction and verification

Use a fresh output directory in the main checkout. The pricing scan refreshes the local derived evidence table. Preserve the pinned Phase 7 replay and repricing ledger.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.p8_prices
.\.venv\Scripts\python.exe -m scripts.phase8 outputs/phase8/repeat
.\.venv\Scripts\python.exe -m scripts.phase8_report outputs/phase8/repeat
~~~

The final run is r3. The initial run used retrospective rosters. The first attempt at the shared-driver check stopped when the post-qualifying pool differed from the pre-lock pool. The corrected replay applies the restriction at both stages. Independent checks validated 2,343 main and 759 restricted decisions, including roster legality, bank, transfers, chips, boosts and raw scores. Phase 7 fixed-strategy round scores matched under all three price assumptions. The dashboard reconciled 264 viewport and filter combinations. Regression checks passed 1,447 Python tests with four skips and 63 Node tests. After the roster correction, 17 focused tests passed and both replay paths ran end to end.

Three Codex workers covered pricing, strategy selection and independent checks. Claude proposed the adverse sale floor. Nine local assignments supplied alternative rules and critical review. No scheduler, production, or frozen evidence changes.
