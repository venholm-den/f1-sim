# Race Workbench Strategy Centre · 17 December 2026

[Portable ZIP](../dist/RaceWorkbench-20261217-strategy-centre.zip) · [Local executable](../dist/RaceWorkbench-20261217-strategy-centre/RaceWorkbench-20261217-strategy-centre.exe)

Extract the entire ZIP before launching the executable. Keep its _internal directory alongside it. Open Fantasy → Fantasy Strategy Centre → Historical example to try the synthetic team without an open market. For current planning, see the [Strategy Centre guide](fantasy-strategy-centre.md).

This local Windows build uses the development checkout including uncommitted changes. It does not activate a new forecast model or change scheduled automation. The latest [chip timing](six-chip-replay.md) and [adaptive selection](adaptive-models.md) comparisons run separately from source. Their research results do not change the packaged recommendations.

## Checks performed

- [Native WebView2 acceptance](../outputs/beta_acceptance/RaceWorkbench-20261217-strategy-centre-99b659bb/acceptance.json) exercised the built application with synthetic forecasts, Research, Replay, deadline protection and the Strategy Centre.
- [Packaged service](../outputs/beta_acceptance/strategy-44baa9a6ce/strategy.json) and [extracted ZIP](../outputs/beta_acceptance/strategy-ffbd44d8b4/strategy.json) passed local browser-mode API tests with isolated workspaces. The example returned three rounds, six chip options and 33 assets. A synthetic open market and frozen FP3 fixture produced a plan. Marking all chips spent removed the recommendation. Restricted assets blocked planning. No team was saved.
- ZIP integrity, bundled asset checks and [preservation of 52 earlier releases](../outputs/beta_acceptance/RaceWorkbench-20261217-strategy-centre-build/preservation.json) passed.
- This was tested locally. Installation on a clean Windows machine, live forecast generation and external delivery were not tested.

ZIP SHA-256 `fce6854751df98846388ed2068a13eeca4dd336065e688fabf598b663cc6560c`
