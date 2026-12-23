# 2027 opener readiness

17 December 2026 · Hold live Fantasy capture and keep Session Forecast paused.

The [race reference](../data/season_reference/2027.json) covers 24 rounds, ten Sprints, eleven teams and 22 drivers. Its Bahrain weekend runs 12–14 March. The Fantasy feed independently determines the deadline. An F1 timetable alone cannot establish it.

The [local audit](../outputs/readiness_2027/r3/audit.json) found no 2027 Fantasy calendar or active opener prices. The configured scoring year is still 2026. The existing Sprint lock parser accepts the 2026 feed convention only. Wait for verified 2027 scoring, eligibility and game lock semantics before implementing that season's overrides. Match all published entrants and prices to the captured opener market, reviewing any team naming differences manually. No previous season prices or teams are substituted.

The disabled Session Forecast task points to 20261121-q-loss-r2. Both it and the separately staged 20261211-bahrain-timetable-r2 passed read-only manifest verification. Only the latter contains the Bahrain timetable fallback. Neither snapshot contains scripts/fantasy_prelock.py. The file check describes the contents of those snapshots and does not imply that the race forecast task runs Fantasy capture. Do not assume activation of a race forecast alone provides pre-lock decisions.

## Reproduce the check

Use a new destination for each run. The audit reads local files and Windows task metadata. Only the report is written. It cannot approve or activate a rollout.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.readiness_2027 --local "$env:LOCALAPPDATA/RaceWorkbench" --candidate C:/code_project/f1-sim-runtimes/20261211-bahrain-timetable-r2 --output outputs/readiness_2027/new-run/audit.json
.\.venv\Scripts\python.exe -m scripts.bahrain_rehearsal --output outputs/readiness_2027/new-run/rehearsal --simulations 1000
~~~

The audit compares the local Fantasy schedule with round identities, formats and weekend dates, tolerating one day for UTC conversion. It checks the exact current schedule digest against quote provenance, active team and driver identities, finite positive prices, quote age under five minutes, a saved starting slot, eligible pre-lock forecasts and the T−20 to T−15 minute final window. Most of these checks should remain pending in the offseason. Counts of slots and available stages are conditional on a matching open event. The production capture must still revalidate the exact team, market, cutoff, packet hash and receipt.

## Offline verification

All six [synthetic Bahrain scenarios](../outputs/readiness_2027/r1/rehearsal/rehearsal_report.json) passed with 1,000 draws per forecast. Timely Sprint qualifying selected SQ. Late or incomplete SQ fell back to FP1. A stale quote blocked saving until refreshed. A timely FIA grid took priority, while FIA information first seen at lock was excluded. Restart, duplicate prevention, closed-lock rejection, replay and scoring were checked. The rehearsal supplied 2026 scoring and a synthetic Sprint-start deadline under an isolated clock. It gives no live timing, eligibility or predictive evidence.

## Reference rehearsal

Checked the [official race dates](https://www.formula1.com/en/racing/2027), [Sprint formats](https://corp.formula1.com/2027-calendar-announced-with-10-sprint-events/) and [driver lineup](https://www.formula1.com/en/latest/article/2027-f1-line-ups-confirmed-in-full-who-is-on-the-grid-for-next-season.4CSw0BzYUotJ459iJ8jEGX). The 2027 Haas pairing is Bearman and Camara. The opening lineup for 2026 included Ocon, but the final 2026 market already contained Camara. Project aliases are distinct from official game IDs. The audit accepts Red Bull Racing as Red Bull while keeping Racing Bulls separate.

A second [isolated rehearsal](../outputs/readiness_2027/r1/season.json) resolved all 24 event and venue pairs, checked the final 2026 archive against the 22 expected drivers and eleven constructors, and exercised six distinct chip slots. This rehearsal deliberately uses the final 2026 market and historical scoring in memory. Its output cannot supply game prices, an entry list or deadlines to the live workflow.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.season_reference_rehearsal outputs/readiness_2027/new-run/season.json
~~~
