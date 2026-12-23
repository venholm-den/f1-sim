# F1 Fantasy replay: extend an opening value tilt (design brief)

Offline season replay of F1 Fantasy (5 drivers + 2 constructors, $100m cap, 2 free transfers/week, extra transfers cost 10 points, chips: wildcard, limitless, triple boost, no negative, extra DRS, final fix). Team value grows when held assets rise in price; budget = bank + current prices of holdings.

Control A "form_own": 2026 season 5,682 points. Control B "local_yield": 5,711 points.
local_yield only changes the OPENING weekend projection. For each asset type separately:
  ratio = projected_points / price; adj = clamp((ratio - median_ratio)/sqrt(n_assets), -0.15, +0.15);
  points *= (1 + adj).
Gains: Australia +18 (opening team BEA HAD HUL OCO VER + HAA RED), China +11. Round 3 (Japan) the Wildcard chip rebuilt both teams to the same squad and bank, so the advantage stopped. 2024 and 2025 unchanged (their rounds 2+ mostly use a timed hybrid forecast; the tilt was not applied there).
2026 rounds 2-16 use a fallback form projection "form_own"; rounds 17-22 timed hybrid.

Phase 4 question: extend the value tilt across the first 3-5 weekends to reach 5,800 in 2026 without harming 2024/2025. Investigate budget growth (price rises), transfer flexibility, driver value and constructor combinations.

Task: propose at most 6 concrete, pre-registered, untuned policy arms. For each give: name, exact rule (formula), which rounds/asset types it touches, why it could add points, and the main way it could lose points. Avoid parameters fitted to 2026 outcomes. Then give 3 falsification checks that would reveal leakage or overfitting. Be concise; plain text, no code.
