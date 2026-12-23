# Decision-focused Fantasy prediction (brief, data only)

F1 Fantasy replay: 5 drivers + 2 constructors, $100m, 2 free transfers (carry 1, max 3), -10 per extra transfer,
one boosted driver scores 2x. An optimiser picks the lineup maximising projected points minus penalties.
Benchmark 5,711 (2026). Post-opening untimed weekends (2026 rounds 2-16) use a "form" projection.
A ridge regression (price, recent form, qualifying) cut driver MAE 11.83 -> 11.38 and constructor MAE
18.14 -> 17.71 yet lost 85 points: in one round it swapped three near-equal drivers and lost 88.
Available per asset: price, projection, 12 historical residual draws, team membership, prior results.

Task, at most 220 words, plain text: propose 4 untuned decision-focused rules (one line rule, one line why
it helps decisions not MAE) covering ranking accuracy, downside risk, uncertainty and constructor-driver
correlation. Then name 2 prediction metrics that track Fantasy points better than MAE.
