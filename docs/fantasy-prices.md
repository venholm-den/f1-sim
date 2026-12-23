# Forecasting Fantasy prices

The offline planner can estimate prices one to four rounds ahead. Each estimate fits a separate ridge regression to completed price transitions in the same season. Its training targets end at the current quote. No current-week points, current price-change fields, future entrant lists or future quotes enter the forecast. This matters because the archived change field usually describes the next quote.

The model uses asset type, current price, a price tier at $18m, two observed price changes, the previous three scores per million and tier interactions. Coefficients shrink toward zero with penalty 10. Changes are capped at $0.6m per round and rounded to tenths. Fewer than 25 training rows or no usable previous score means flat pricing. These assumptions are exploratory and the archive has been inspected.

## Walk-forward results

Mean absolute error in millions, with each origin weekend weighted equally after averaging matched assets. Origins start at round four of 2024–26. The benchmark extends the old half-speed price trend linearly with a cap of $0.3m per step.

| Rounds ahead | Flat | Trend | Regression |
|---:|---:|---:|---:|
| 1 | 0.346 | 0.295 | 0.239 |
| 2 | 0.588 | 0.512 | 0.421 |
| 3 | 0.807 | 0.711 | 0.652 |
| 4 | 0.986 | 0.887 | 0.830 |

Regression reduced next-round error by 31% against flat pricing. In 2024 alone the trend was slightly better one round ahead ($0.261m vs $0.272m). A total of 96 asset and horizon pairs lacked a future match and were excluded from all three scores. Historical quote availability is reconstructed. The samples overlap, and the table measures prices only.

[Annual errors](../outputs/price_review/20261216/mae.csv) · [All predictions](../outputs/price_review/20261216/predictions.csv) · [Source hashes](../outputs/price_review/20261216/protocol.json)

~~~powershell
.\.venv\Scripts\python.exe -m scripts.fantasy_price_review outputs/price_review/new-run
~~~
