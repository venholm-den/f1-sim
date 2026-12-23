# Fantasy race weekend rehearsal (23 December 2026)

`scripts/fantasy_weekend_rehearsal.py` replays 2026 rounds 17 (Singapore, Sprint), 18 (United States) and 19 (Mexico City) in a fresh workspace on a simulated clock. It saves T1, T2 and T3 by hand at round 17, then runs the hourly forecast-runner checks and a two-minute pre-lock poller through each weekend, collects the post-race points and lets T3 roll on by itself. The official feed is served from the archived captures, all network access is blocked and Discord posts are recorded locally. Real teams, archives and Discord are not touched.

~~~powershell
.\.venv\Scripts\python.exe scripts\fantasy_weekend_rehearsal.py C:\code_project\f1-sim <fresh folder>
.\.venv\Scripts\python.exe scripts\fantasy_weekend_rehearsal.py C:\code_project\f1-sim <fresh folder> --hourly-only --rounds 18,19
~~~

## What was real and what was simulated

- Official pre-lock prices exist for rounds 18 to 23 only. The round 16 and 17 captures start after their locks. Round 17 used its first capture (taken after the Sprint, before the race) as the pre-lock quote.
- The 2026 Singapore forecasts have no Sprint points, constructor projections, Sprint grid or simulation draws, so no 2026 Sprint weekend can be replayed from real forecasts. The rehearsal built a synthetic SQ forecast from the real Singapore SQ driver projections, with made-up Sprint points, constructor points, grid and draws.
- Rounds 18 and 19 use the real frozen FP2 and FP3 forecasts. They predate saved draws, so the chance to beat Keep is not available for them.
- Each fresh quote during the deadline window reuses the latest real capture taken before that time.

## Results

With the poller, every team froze between 20 and 15 minutes before each lock, T3 rolled from 17 to 18 (Keep, 3 free transfers) and from 18 to 19 (five transfers in, bank $0.1m, 2 free transfers), and each weekend got one moves post and one reminder.

Fixed in this change:

1. On the Sprint weekend the moves post and team columns suggested transfers for every team, T3 included, while T3 froze Keep under the live Sprint Keep policy. Following the post would have moved the game team away from T3's own record. Sprint weekends now suggest Keep, say why, and send no reminder.
2. With the hourly runner alone no team was ever frozen, because no hourly tick falls between 20 and 15 minutes before an on-the-hour lock. T3 then dropped out of the next weekend without a warning. It now reports `needs_review`, which the automation health records as a warning.
3. The reminder went out in the same tick as the moves post. It now starts one hour before lock.
4. A post without simulation draws read "— to beat Keep". The chance is now left out.

Not changed:

- The 2026 protected runtime that the hourly task runs predates T3 and the alerts. A new sealed runtime and a separate pre-lock poller task (every one to two minutes in the final 90 minutes) are needed before T3 can work in 2027.
- In Mexico the FP3 forecast's roster had HIR instead of OCO, so every team's frozen pick fell back to FP2. The fallback is safe, but the forecast roster should follow the race entry.
- The Singapore market listed LAW twice (one inactive). The active entry was used correctly.
