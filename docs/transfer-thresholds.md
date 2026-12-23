# Transfer thresholds against Keep

Retain advisory seed checks and Sprint Keep. Standard paid-allowed optimisation with unanimous support averaged +3.20 points against Keep on five later timed events. Its only win was +72 in Mexico City. Removing that event leaves −14.00 per weekend. No evidence here supports a live threshold.

## Method

The [reconstructed replay](expanded-history.md) supplies 60 synthetic held teams, priced at reconstructed quotes with two free transfers. The study validates all three report hashes against the existing evidence manifest and requires identical historical inputs, held teams, stages and skips. Terminal session timing uses a proxy lock. Thirteen stage-only weekends are displayed separately and excluded from selection.

For each of free-only and paid-allowed optimisation, compare Keep and 15 rules. Require at least 0, 10, 20, 40 or 60 projected points over Keep after fees, using seed 42 alone, two of three seeds or all three. Each supporting seed must independently select the same seven assets and boost and clear the margin. A boost-only change counts as an action. Otherwise keep the original team and boost. A vote is a simulation stability check, not a calibrated probability of beating Keep. Only the projected fields and lineup identities determine the choice. Each weekend receives one score, including zero when keeping.

Select by highest total realised gain in the timed 2024–25 sample per format and policy. Break ties by fewer changes, then Keep, then more votes and a higher margin. Apply that choice to timed 2026. Prior studies already inspected these seasons, so this evaluation is retrospective and vulnerable to selection effects. Adjacent teams share recent history.

## Selected rules and mean points over Keep

| Format | Policy | Votes | Margin | 2024–25 | 2026 | 2026 actions / events |
|---|---|---:|---:|---:|---:|---:|
| Standard | Free | 3 | 10 | +0.67 | −2.80 | 5 / 5 |
| Standard | Paid allowed | 3 | 10 | +2.73 | +3.20 | 4 / 5 |
| Sprint | Free | 3 | 60 | +13.09 | 0 | 0 / 1 |
| Sprint | Paid allowed | 3 | 60 | +11.00 | 0 | 0 / 1 |

Standard paid-allowed results with zero margin in 2026 were −3.00 for seed 42, −3.80 for majority and +3.20 for unanimity. Raising the unanimous margin to ten changed no decisions in either period. The Sprint winners acted on only two of eleven development events. Every seed backed the same losing Sprint move at ten points in Singapore (−82). The larger selected margin avoided it. One event cannot establish Sprint reliability.

## Reproduction

Run from the main checkout with a new destination and the expanded replay evidence manifest.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.transfer_thresholds outputs/expanded_history outputs/transfer_thresholds/new-run
~~~

[Full grid](../outputs/transfer_thresholds/20261216-r2/summary.csv) · [Weekend decisions](../outputs/transfer_thresholds/20261216-r2/decisions.csv) · [Protocol](../outputs/transfer_thresholds/20261216-r2/protocol.json)

## Workbench comparison

In Fantasy, open **Before team lock → Transfer risk** for a held team with verified paired draws. Try a minimum expected net gain and a minimum simulated chance of beating Keep. A move needs a strictly positive expected gain even when the floor is zero. The initial 50% win threshold is illustrative. Ties count separately from wins.

The optional independent-run filter requires that the specific displayed move beats Keep in expected points in every independent check, including its boost and fees. A missing check or split batches cannot satisfy it. This measures a different question from whether each optimiser chose the same lineup in the study. Criteria are local to the view and do not modify or save a selection.
