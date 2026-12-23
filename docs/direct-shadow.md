# Direct Fantasy pre-lock shadow

Use a separate archive for this experiment. The [Fantasy runner](fantasy-shadow-2027.md) defaults to simulation and form. The optional Direct mode produces two practice projections and fits Direct before decision lock. In a checkout with local game and forecast records, the command is

~~~powershell
.\.venv\Scripts\python.exe -m scripts.fantasy_shadow_2027 . . outputs/fantasy_shadow_2027/direct1 --direct "$env:LOCALAPPDATA/RaceWorkbench"
.\.venv\Scripts\python.exe -m pytest -q tests/test_direct_shadow.py tests/test_fantasy_shadow_2027.py tests/test_direct_fantasy.py
~~~

The first two arguments select the saved decisions and market workspaces. The last selects the historical library containing the pre-season race exports. Use the original checkout for the checksum-pinned Direct replay and 2023–26 market archive. Use the same arguments on subsequent passes to score completed weekends. Nothing schedules itself or alters the game.

## Evidence and decisions

The runner verifies the version 4 saved packet, matching pre-lock quote, schedule and team. It binds the frozen manifest to that packet and checks the hashes of practice features, venue, weather and overtaking settings. Sprint handling reuses the frozen grid checks including FIA documents and fallback from incomplete SQ. Missing evidence blocks the decision. Start early enough in the final five-minute capture window for completion by T−15.

Control uses the frozen practice features. Combined applies the existing retirement risk and distance models, a recent qualifying grid adjustment and completed-lap classification. Each uses 2,000 simulations under each of seeds 42, 123 and 777. Every seed must cover the same priced assets as the saved decision. The final Direct model fits driver and constructor category regressions from earlier timed origins only, using the pinned Direct archive and earlier verified category outcomes. The retained packet contains pooled control, combined and Direct means, history keys, source fingerprints and decision gains.

The 30 earlier race exports and recent qualifying adjustment use a fixed pre-season 2025–26 library. The frozen features already include the forecast producer's own season context. Available 2027 Fantasy Tools captures observed by the decision time supply earlier completed scoring categories and earlier pit bonuses. Missing captures leave only historical features and zero pit bonus. Estimated passes use 2026. These constraints and the frozen producer's settings may differ from reconstructed historical replays.

The Direct and form proposals, equal split and Keep compete on their worst opening gain after fees across both models. The results compare the saved action and alternatives against Keep, resetting to the real held team for each lock. This tests ordinary transfers independently of championship chip inventory and team carryover.

## Verification

The [isolated FP1 rehearsal](../outputs/direct_shadow_rehearsal/synthetic-r2) exercised generation, capture, retries and completed scoring on the saved synthetic Bahrain packet using an isolated clock and the 2026 scoring override. Input validation also passed on the synthetic FIA, SQ and incomplete SQ fallback packets. No real 2027 result was tested. Production remains blocked pending verified 2027 Fantasy rules and deadlines.
