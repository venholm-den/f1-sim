# Fantasy non-classification experiment

The source forecast now selects constructor pit-stop history from a checksum-verified archive captured no later than the forecast's feature cutoff, and accepts only rounds strictly earlier than the target. Without a verified vintage, historical pit-stop points are omitted instead of using a recent capture. This does not update deployed runtime snapshots.

From the repository root:

~~~powershell
.\.venv\Scripts\python.exe -m scripts.fantasy_nc_experiment --year 2026
~~~

The isolated diagnostic reuses frozen standard-weekend FP3 forecasts, verified archived pre-lock market prices and official completed Fantasy scores. It compares the archived expected race non-classification penalty with a flat field estimate and a historical team estimate shrunk toward the field by 30 starts. Estimates use only earlier rounds from an archive captured before each forecast cutoff. Explicit race non-classification components are used instead of a generic retirement flag; race disqualifications are not fitted as non-classification. Evaluation labels are taken from the Fantasy Tools race components only when their totals match the official Fantasy race totals, by archived asset identity.

Only the expected penalty is replaced, once for the driver and once in the constructor's aggregate. This does not change the race simulation or attempt to jointly resimulate the other components of an unclassified result. Lineups are independently optimised as fresh $100m drafts with a 2x driver. Incomplete rosters are skipped rather than substituting prices or drivers. This is a research diagnostic, not a replacement for held-team transfer comparisons or evidence for promotion.

Results are written under outputs/fantasy_nc_experiment. In the initial São Paulo and Qatar comparison the team estimate had a lower Brier score, but expected too many unclassified drivers and neither lineup nor 2x pick changed. Mexico City was ineligible because the frozen driver roster did not have full matching price coverage.
