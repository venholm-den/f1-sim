# Fantasy deadline automation

This source change does not enable a task by itself. Sealed versions from before 24 December 2026 do not include the poller alerts. A future rollout needs verified season rules and an official game deadline, a new runtime with its own suite, and separate activation. Do not point a checkout script at an older runtime's libraries.

## Capture policy

The main forecast CLI checks saved teams after its regular run. Its hourly frequency cannot guarantee a final pre-lock decision. The separate pre-lock command supports polling every one to two minutes during the final 90 minutes. Each invocation returns immediately when no check is due. It requires an existing official Fantasy schedule collected by the normal market collector.

- From 90 minutes before lock the job checks readiness for the saved T1 and T2 plans.
- From 45 minutes before lock, it refreshes the current official market when the quote is missing, outside the window, missing a schedule hash, or at least five minutes old. This bypasses the background six-hour cadence. No Fantasy Tools download is made on this path.
- Between 20 and 15 minutes before lock, it freezes the first eligible comparison for each slot, records the actual save time and verifies the saved packet. This leaves time for retries. A later forecast or lineup is outside that saved recommendation. The historical season scorecard can independently evaluate the latest inputs at the 15-minute cutoff.
- A missing or changed team, failed market request, conflicting roster or changed deadline leaves the slot open for a subsequent poll. A missed cutoff does not backdate a decision. A packet does not represent a game submission.
- The latest official schedule remains under data/fantasy_market/schedules. Each new collection stores a content-addressed schedule, observation time and source in revisions, and records request, receipt and post-parse availability times for the price capture. Earlier archives retain their original provenance.

Saved comparisons remain under outputs/fantasy_decisions in the team workspace. The deadlines subdirectory contains the separate slot receipts and readiness, skip and error records. It follows the same desktop junction as the teams. Successful retries verify the packet and reuse the receipt even when the market changes. The independent CLI returns a nonzero exit code for review conditions. The regular hourly runner reports these as warnings so a failed Fantasy read cannot block race forecasts.

## Tool team (T3)

T3 is run by the tool. Save its first team once in Fantasy, like T1 or T2. After that, each deadline check and each visit to Fantasy starts T3 for the new weekend from its own frozen pick. The pick comes from the latest earlier weekend's verified T3 receipt in the deadlines folder. It carries forward that pick's selected lineup and its bank. Free transfers become 2 plus at most one unused transfer carried over. If the held 2× driver is no longer active, the boost moves to the first active held driver. If an asset has left the official market, the roll stops with `needs_review` and T3 must be saved by hand. It also stops with `needs_review` when T3 ran on an earlier weekend but has no frozen pick, for example because no deadline check ran between 20 and 15 minutes before that lock. The hourly runner alone never lands in that window, so T3 needs the pre-lock poller below. The normal deadline checks then compare and freeze T3 like any saved team, and the Discord moves post includes it. It does not play chips, and there is still no route to submit it to the official game, so the moves must be entered there by hand.

## Discord moves post and lock reminder

The main forecast CLI also runs `src/app_services/fantasy_alerts.py` after the deadline check. It sends at most two Discord messages per weekend, and only when `--discord` is on:

- **Moves post.** Once every saved team's comparison uses a final pre-lock forecast (FP3, or SQ/FIA on a Sprint weekend), or from 150 minutes before lock at the latest, it posts each team's suggested move against Keep, the gain, the chance to beat Keep when the forecast saved simulation draws, and the free-transfer option. On a Sprint weekend the suggestion is Keep for every team, the live policy and what T3 freezes, so the post never asks for a T3 move the tool will not record.
- **Lock reminder.** From one hour before lock, so the hourly runner sends it on a later tick than the moves post, it lists teams whose free-transfer option has a positive gain and that have not been saved again in the app since the moves post. The app cannot see the official game, so saving the team again is how it learns that the change was made.

It uses `FANTASY_DISCORD_WEBHOOK_URL` when set, otherwise `DISCORD_WEBHOOK_URL`. Receipts live under `outputs/fantasy_decisions/alerts/<season>_<round>_<lock>/`. Delivery is reserved before the request, so an uncertain delivery is flagged for review and never re-sent. A rejected request is retried on the next run. Without `--discord`, or with `python -m scripts.fantasy_prelock --workspace <dir> --alerts`, the messages are written as `moves.preview.json` and `reminder.preview.json` and nothing is sent.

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

Add `--discord --env-file C:\code_project\f1-sim\.env.automation` and the same run also sends the moves post and the lock reminder when due, as the hourly runner does. It only does so in the last 90 minutes before lock, so the reminder goes out at T-60 rather than on whichever hourly run comes next. If the hourly runner holds the Fantasy lock at that moment, the poll returns `busy` and the next one does the work.

## Pre-lock poller task

`scripts\install_fantasy_prelock_task.ps1` registers the poller as the Windows task `F1 Sim - Fantasy Pre-lock`. It runs the command above every two minutes with `pythonw.exe`, so no console window flashes up. The runtime check accepts `pythonw.exe` beside the `python.exe` the runtime was sealed with. Outside the 90 minutes before a lock each run exits at once, so the task can stay on all season. It does not change the hourly task.

~~~powershell
.\scripts\install_fantasy_prelock_task.ps1 -RuntimePath C:\code_project\f1-sim-runtimes\NEW_VERSION
~~~

The script refuses a runtime that is not sealed, fails verification, or predates the poller alerts. Before replacing a task of the same name it exports it to `outputs\model_rollout\<stamp>-fantasy-prelock\task-before.xml`, and it writes the new definition beside it. `-Disabled` installs it switched off. `-Remove` exports the task and unregisters it.

The same launcher offers fp3, practice-grid and boxbox modes. They route to their packaged commands after verification. The legacy practice-grid trial remains pinned to its original 2026 fit and its reviewed event map. Do not reuse the fit or infer future deadlines for a new season.
