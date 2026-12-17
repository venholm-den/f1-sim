# Fantasy deadline automation

This source change does not enable a task. Existing sealed versions do not include it. A future rollout needs verified season rules and an official game deadline, a new runtime with its own suite, and separate activation. Do not point a checkout script at an older runtime's libraries.

## Capture policy

The main forecast CLI checks saved teams after its regular run. Its hourly frequency cannot guarantee a final pre-lock decision. The separate pre-lock command supports polling every one to two minutes during the final 90 minutes. Each invocation returns immediately when no check is due. It requires an existing official Fantasy schedule collected by the normal market collector.

- From 90 minutes before lock the job checks readiness for the saved T1 and T2 plans.
- From 45 minutes before lock, it refreshes the current official market when the quote is missing, outside the window, missing a schedule hash, or at least five minutes old. This bypasses the background six-hour cadence. No Fantasy Tools download is made on this path.
- Between 20 and 15 minutes before lock, it freezes the first eligible comparison for each slot, records the actual save time and verifies the saved packet. This leaves time for retries. A later forecast or lineup is outside that saved recommendation. The historical season scorecard can independently evaluate the latest inputs at the 15-minute cutoff.
- A missing or changed team, failed market request, conflicting roster or changed deadline leaves the slot open for a subsequent poll. A missed cutoff does not backdate a decision. A packet does not represent a game submission.
- The latest official schedule remains under data/fantasy_market/schedules. Each new collection stores a content-addressed schedule, observation time and source in revisions, and records request, receipt and post-parse availability times for the price capture. Earlier archives retain their original provenance.

Saved comparisons remain under outputs/fantasy_decisions in the team workspace. The deadlines subdirectory contains the separate slot receipts and readiness, skip and error records. It follows the same desktop junction as the teams. Successful retries verify the packet and reuse the receipt even when the market changes. The independent CLI returns a nonzero exit code for review conditions. The regular hourly runner reports these as warnings so a failed Fantasy read cannot block race forecasts.

## Future launch commands

Run from the new sealed snapshot using the interpreter registered with that snapshot. Omit --workspace when the snapshot shares the original team and market archives. Supply --workspace with the desktop data path when teams are stored separately.

~~~powershell
$Python = 'C:\code_project\f1-sim\.venv\Scripts\python.exe'
& $Python -m scripts.forecast_runtime verify
& $Python -m scripts.forecast_runtime prelock
~~~

The prelock command without --tick is a read-only readiness preview. The following invocation can perform a market refresh and write local decisions. It is intended only after rollout.

~~~powershell
& $Python -m scripts.forecast_runtime prelock --tick
~~~

The same launcher offers fp3, practice-grid and boxbox modes. They route to their packaged commands after verification. The legacy practice-grid trial remains pinned to its original 2026 fit and its reviewed event map. Do not reuse the fit or infer future deadlines for a new season.
