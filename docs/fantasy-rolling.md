# Three to five rounds of Fantasy planning

The offline planner accepts one to five consecutive markets. Replan after every lock with the latest bank, roster, chip inventory and free transfers. Only the opening action is actionable. To replay from the project root, choose a fresh destination.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.rolling_replay --output outputs/rolling_replay/new-study
~~~

~~~python
from src.fantasy_rolling import plan_rolling

result = plan_rolling(
    projected_weeks, held_assets, bank, free_transfers,
    triple_available=True, rounds_left=8,
)
opening_move = result['steps'][0]
~~~

Use [two-week planner](fantasy-horizon.md) input conventions. Keep identities constant and supply only then-available price and score forecasts. Include this week in rounds_left. It defaults to the supplied window, which places no value on saving the chip beyond it.

## Method

- Use the previous study's recent form, prior circuit and Sprint forecasts, with either unchanged prices or direct estimates for each future round. The model reads prices up to the opening round and outcomes strictly earlier. Later markets are observed only when the replay advances.
- Start with the held lineup. At each depth add five highly ranked rosters from the regular optimiser plus one constrained to leave a free transfer, using the opening holdings revalued at that depth. Reprice every transition against its own cash and holdings. Deduct transfer fees, then roll over up to one unused allowance. Retain up to five highest-scoring paths for each chip inventory. The shortlist omits some affordable future choices, including potential chip specialists. This is an approximate search.
- The season model's Triple Boost uses separate 3× and 2× drivers. Assign these in projected order and score the locked assignments on realised points. Compare spending now, later in the window or keeping an unspent chip using the existing reserve of up to 28 points beyond the window. The reported expected total excludes that reserve. Other chips are excluded. This assumes one available Triple Boost per season starting in round four. It does not verify past chip availability against an account.
- Each season starts with a synthetic $100m team at round four. If any strategy loses a held asset from the active market, all restart together and preserve spent chips. Reconstructed markets and calendar corrections may differ from information at lock. These linked paths use simple form estimates independent of the race experiments. Do not treat each round as an independent trial.

[Annual results](../outputs/rolling_replay/r1/summary.csv) · [Moves and conditional plans](../outputs/rolling_replay/r1/replay.json)

## Results

| Horizon | Flat prices | Projected prices |
|---|---:|---:|
| 1 | 11,425 | Same current prices |
| 2 | 11,374 | 11,325 |
| 3 | 11,473 | 11,684 |
| 4 | 11,474 | 11,509 |
| 5 | 11,452 | 11,509 |

Each row covers 62 weekends with one Triple Boost used each season. The three-round projected policy gained 259 over one week, or 4.18 points per round. Annual gains were +34, +42 and +183. It made 126 transfers and paid 80 points versus 128 and 60 for one week. Triple Boost moved from round four in all seasons to rounds five, six and five respectively. The three-round flat and projected policies used it in the same rounds.

Without the chip, five flat rounds scored 11,296 versus 11,314 for one. Nine synchronised restarts including the initial three drafts explain why the comparison baseline differs from the earlier two-week replay. The planner selected here is the best among multiple inspected alternatives. Price, transfer and chip effects interact. Test the three-round candidate prospectively alongside one week before considering activation.
