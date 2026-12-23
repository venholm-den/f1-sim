# Rolling transfer flexibility and budget value

None of four challengers exceeded 5,500. Flex finished closest at 5,322, down 110 on control. Mix scored 188 more than control across three seasons, gaining 115 and 221 before losing 148 in 2026. Keep it as a prospective challenger only. The archive has already been inspected and these outcomes vary sharply by season.

| Policy | 2024 | 2025 | 2026 | Total |
|---|---:|---:|---:|---:|
| Control | 4,701 | 5,180 | 5,432 | 15,313 |
| Flex | 4,628 | 5,331 | 5,322 | 15,281 |
| Value | 4,794 | 5,070 | 5,184 | 15,048 |
| Mix | 4,816 | 5,401 | 5,284 | 15,501 |
| Long | 4,659 | 5,279 | 5,286 | 15,224 |

All 71 control decisions reproduced the archived five-point Final Fix policy. Independent scoring checked all 115 policy decisions for 2026.

## Decision rule

These policies start with the adaptive three-week opening comparison, dynamic chip calendar and five-point Final Fix buffer. They preserve the draft, chip weekends, forced exits and finale. On each other weekend, compare the usual team with extra candidates generated using today's market and historical scores. The portfolio score adds projected asset price changes and a value for carrying a third free transfer to the current unadjusted point forecast after actual transfer fees. Replan every week, including weekends with only form evidence.

- **Flex** values the carried transfer at three points. A candidate with one fewer transfer allowance competes with the original team. Both pay fees using the real allowance. Carry receives no credit before a planned Wildcard or Limitless.
- **Value** adds three points per million of predicted one-round price growth. This uses the project's walk-forward ridge forecast from prior results and the current quote.
- **Mix** combines both terms.
- **Long** uses Mix with prices projected three rounds ahead, capped at the finale.

The price adjustment helps generate candidates. Their actual boost is reset to the strongest unadjusted projected driver and predicted appreciation counts once per asset. The search compares a small set of candidate teams. It approximates future transfer and budget usefulness without solving every possible remaining season path. Future chip plans are conditional and use the original no-chip anchor until the next round.

## Reproduction

Run in the main checkout with archived inputs and a fresh output directory.

```powershell
.\.venv\Scripts\python.exe -m scripts.portfolio55 outputs/portfolio55/check
.\.venv\Scripts\python.exe -m pytest -q tests/test_portfolio55.py
```

[Annual results](../outputs/portfolio55/r1/annual.csv) · [Round scores](../outputs/portfolio55/r1/events.csv) · [Scoring limitations](audit-fantasy-2026.md)
