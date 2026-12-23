# Matched Fantasy transfers

The consensus policy averaged 201.18 points before chips. Its advantage over Direct was uncertain at +2.34 points per lock (paired 95% interval −5.75 to +10.84). Keep this challenger offline.

| Policy | Plain net | Drivers | Constructors | Boost | Fees | vs Keep | Chip plays | With chips | Timing only |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Keep | 177.45 | 0 | 0 | 0 | 0 | 0 | 0 | 177.45 | 0 |
| Form | 193.52 | 4.07 | 9.00 | 5.27 | −2.27 | +16.07 | 3 | 196.27 | +3.02 |
| Direct | 198.84 | 0.77 | 15.59 | 5.70 | −0.68 | +21.39 | 5 | 201.11 | +2.27 |
| Consensus | 201.18 | 4.64 | 12.41 | 7.14 | −0.45 | +23.73 | 2 | 203.93 | +2.34 |

Each of 44 locks starts with the same holdings, bank, free transfers, held double and spent chips from the preceding round of [three-week simulation control](unified-replay.md). Limitless restores the previous boost. Three of 47 timed locks had inactive holdings, making Keep infeasible (Singapore, US and São Paulo 2024). Each row compares a single decision. Later holdings reset to control. Season totals would double-count chip opportunities.

The one-week optimiser generates two ordinary lineups from historical form and Direct. Consensus scores each lineup including fees under both projections and chooses the largest worst-case projected gain against Keep. Zero gain defaults to Keep. It chose Direct 28 times, form 10 and Keep six. Driver and constructor columns count the change in base points. Boost counts only the extra multiplier share. Minor discrepancies reflect rounding.

Both calendars use the same future opportunity estimates. Consensus plays a chip only when both calendars agree, using the chosen model's chip lineup (form if Keep won). With chips includes roster changes. Timing only measures average gain over plain Direct when each policy's chip decision is executed by the same Direct lineup engine. This isolates timing from model-specific lineups. Final Fix stays outside this pre-lock comparison. Two to five chip plays per challenger cannot establish a reliable timing preference.

Consensus beat Keep by 23.73 (14.11 to 33.20) and form by 7.66 (−2.43 to 17.05) before chips. On ten Sprints it gained 22.70 over Keep (−2.70 to 50.30), trailing form by 14.60. On 34 standard rounds it gained 24.03 over Keep (14.41 to 33.68). The previous Sprint study used a different opening team. These intervals use 10,000 paired lock resamples with seed 20261218. Shared seasons and serially related teams limit independence. Archived prices, activity flags and proxy deadlines make this retrospective evidence.

## Reproduction

Run against the pinned control replay and verified Direct archive with a fresh output directory.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.matched_transfers outputs/matched_transfers/new-study
.\.venv\Scripts\python.exe -m pytest -q tests/test_matched_transfers.py
~~~

[Summary](../outputs/matched_transfers/r2/summary.csv) · [Per-lock decisions](../outputs/matched_transfers/r2/decisions.csv) · [Hashes and exclusions](../outputs/matched_transfers/r2/protocol.json)
