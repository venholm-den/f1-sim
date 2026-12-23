# Fantasy shadow validation for 2027

This companion to the [race validation runner](race-shadow-2027.md) evaluates the first no-chip transfer on identical saved teams. It reads existing local evidence only. Each invocation checks for eligible captures and scores earlier ones against completed markets. It never schedules itself, saves a game team, posts messages or activates models.

Run from the main checkout. The arguments are the directory containing outputs/fantasy_decisions, the PC market workspace and a separate archive directory. For example, when those two workspaces are the main checkout, use the following command.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.fantasy_shadow_2027 . . outputs/fantasy_shadow_2027/cohort1
~~~

## Eligibility and limits

- The runner returns rules_pending until the application has verified 2027 scoring. The schedule must also resolve an open game deadline through the existing Fantasy lock parser. The 2026 Sprint alias is never assumed for 2027. See [opener readiness](readiness-2027.md).
- Use a verified version 4 pre-lock comparison from a saved team with its held multiplier, no exclusions and no forced assets. An eligible comparison must be saved and checked between 20 and 15 minutes before lock. The official quote must still be less than five minutes old. A prior forecast alone cannot trigger capture. With scheduling paused no capture will happen unattended.
- This runner compares Keep, the saved action, simulation, historical form, their equal mix and opening consensus. This default simulation/form cohort is separate from the optional [Direct/form cohort](direct-shadow.md). Neither replays the entire championship path. Changes in holdings reset to the actual saved team on every lock.
- Form uses only earlier completed local Fantasy Tools observations captured by decision time, matched by asset type and code. It falls back to price priors with no history. Each proposal plans up to three weeks and only its first move is scored. Consensus maximises the lower gain against Keep across simulation and form after fees. Ties prefer Keep. No chip effects are claimed.
- Keep each suite archive separate. A hash pins the code and rules. Captures and results use write-once local files on a filesystem supporting hard links. Repeating the command retrieves the existing score. Only a single complete official results snapshot covering selected assets can score a decision. Corrections require a separate audit. Counts remain separate by forecast stage and team slot. Two teams in one weekend are correlated.
- The local clock, market provenance and the original saved packet are trusted. Checksums detect accidental changes. No independent external timestamp is asserted.

## Rehearsal

The [synthetic Bahrain store](../outputs/fantasy_shadow_rehearsal/synthetic-r2) uses an archived synthetic FP1 packet, fake prices and scores, an isolated clock, the 2026 scoring table and a synthetic Sprint deadline. It exercised capture, duplicate prevention, result matching and repeated scoring. No real 2027 evidence has been collected.
