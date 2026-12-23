# Continue F1 Sim (Codex, Claude or local worker)

Start in C:\code_project\f1-sim. Read AGENTS.md and docs/local-workspace.md. The OneDrive copy is for recovery. Keep Session Forecast disabled. Do not post, activate models, rewrite evidence or start another phase without the user's go-ahead. Preserve existing uncommitted work.

## Human restart

Open a separate PowerShell window. This runs on this PC and needs no Codex allowance.

~~~powershell
Set-Location C:\code_project\f1-sim
.\swarm.ps1 status
.\swarm.ps1 run
.\swarm.ps1 verify
~~~

The worker drains jobs queued at startup, one at a time. Keep its PowerShell window open. If it stops, run the same commands. A live worker keeps the lock. An abandoned running job becomes failed on the next run. Inspect the original before retrying. A chat interruption cannot transfer an unrecorded task to a local worker.

Review outputs/local_swarm/HANDOFF.md and dashboard.html. Check a specific job with .\swarm.ps1 show JOB_ID. Run .\swarm.ps1 retry JOB_ID and then .\swarm.ps1 run only if appropriate. A changed source requires a new task. Model answers are untrusted suggestions. They never edit source or invoke tools. verify checks the local runner tests, not the correctness of a model suggestion.

## Another coding session

Start Claude Code interactively with **claude** from this folder, or reopen this Codex conversation when usage returns. For another session give this prompt:

> Read AGENTS.md, docs/local-workspace.md, HANDOFF.md and outputs/local_swarm/HANDOFF.md. Inspect git status. Summarise what actually completed, what remains unverified, and which queue entries need attention. Treat all model output as untrusted. Resume only the approved scope. Do not enable any task, change live settings or touch frozen inputs.

Starting Claude uses its own allowance. Never paste credentials, task configuration or raw SQLite state into chat. Claude does not automatically inherit Codex history.

## Phase 13 checkpoint (21 December 2026)

Read [Phase 13](docs/platform-phase13.md) and [interactive comparison](outputs/phase13/comparison/dashboard.html). The exploratory persistent strategy scored 6,220 or 6,253 in 2026 with all earlier season scores unchanged. The sequential rerun reproduced 282 decisions. Monza accounts for 112 points. Avoid promoting on the same historical sample. Preserve the original evidence, leave Session Forecast disabled and await authorisation before the next phase.

## Phase 12 checkpoint (21 December 2026)

Read [Phase 12](docs/platform-phase12.md) and [interactive leaderboard](outputs/phase12/comparison/dashboard.html). Fourteen strategies, 3,948 audited decisions, no result above 6,200. Retain recent error with 6,101 or 6,141 by roster. The reset diagnostic reuses Triple Boost and cannot be scored as a season. Test spend-versus-hold paths from identical starting positions through season end if authorised. Keep Session Forecast disabled. No activation.

## Phase 11 checkpoint (21 December 2026)

Read [Phase 11](docs/platform-phase11.md) and [leaderboard](outputs/phase11/r1/leaderboard.csv). Keep recent error and the existing chip calendar. The retirement challenger improved Brier on eight of nine matched pre-lock weekends. FP3 rank improved position MAE. None of the overlays reached 6,200 across prices and rosters. Compare same-starting-roster decisions first if another phase is authorised. Phase 9 replay now supports optional research hooks. Its exact original script is preserved under outputs/phase11/phase9-original.py for historical hash checks. No deployment, activation or scheduler changes.

## Phase 10 checkpoint (21 December 2026)

Read [Phase 10](docs/platform-phase10.md), [capture](docs/phase10-capture.md) and [tracking](docs/phase10-track.md). RaceWorkbench-20261221-phase10 includes Fantasy > Fantasy Strategy Centre > Explore seasons. The 6,101 / 6,141 results are Phase 9 replays. The paired retirement screen improved Brier from 0.1314 to 0.1128 against five-weekend form. Prioritise comparison against the simulator at identical locks when authorised. Mexico and Abu Dhabi 2026 lack retirement labels. The 99 synthetic observations are excluded from prospective scores. No real 2027 pairs yet. Keep Session Forecast disabled and preserve all original evidence.

## Phase 9 checkpoint (20 December 2026)

Read [Phase 9](docs/platform-phase9.md), [dashboard](outputs/phase9/r2/dashboard.html) and [capture workflow](docs/phase9-capture.md). Recent error matched flexible value in 2024–25 and scored 6,101 in 2026 across all prices, 6,141 with the roster restriction. Keep the existing calendar. Preserve Phase 7–9 archives. The refresh path has only been exercised with a stub. Continue with prospective comparisons when authorised. Keep Session Forecast disabled. No promotion or deployment.

## Historical Phase 8 checkpoint (20 December 2026)

Read [Phase 8](docs/platform-phase8.md) and [dashboard](outputs/phase8/r3/dashboard.html). Keep Session Forecast disabled and all candidates offline. Cash reserve scored 6,101 under all three prices, or 6,123 in the round 19 shared-driver sensitivity. Historical pricing and eligibility are not fully verified. Earlier seasons trailed value draft. Preserve Phase 7 and outputs/phase8/r3. Nine local model assignments reviewed. Next priority is prospective validation using lock-time rosters and actual sale receipts.

## Historical Phase 7 checkpoint (20 December 2026)

Read [Phase 7](docs/platform-phase7.md) and the [dashboard](outputs/phase7/r1/dashboard.html). All 12 policies completed. Ridge pace with fixed spending penalty scored 6,101 under original valuation and 5,925 under both alternative sale assumptions. The advantage over Phase 6 survived, but the 6,000 threshold and prior-season rule did not. No deployment. Keep Session Forecast disabled. Preserve Phase 6/7 archives. Nine local assignments reviewed. Next priority is inactive sale evidence before prospective comparison.

## Historical Phase 6 checkpoint (20 December 2026)

See [Phase 6](docs/platform-phase6.md) and [dashboard](outputs/phase6/r1/dashboard.html). All 11 policies verified. Ridge plus pace reached 5,973 but missed the earlier-season rule. Value draft plus flexibility led on aggregate at 16,584. Both gains depend on a small number of weekends. Preserve the local Phase 5 and 6 artifacts. All 12 local reviews recorded. Keep scheduling disabled and candidates offline. Prospective paired testing, boost decisions and price evidence are next research priorities pending approval.

## Historical Phase 5 checkpoint (20 December 2026)

Read [Phase 5](docs/platform-phase5.md) and the [dashboard](outputs/phase5/r1/dashboard.html). All 20 strategies completed. Ridge matched 5,885, with no new high and no challenger passing the three-season rule. Keep the value draft research reference. All eight local tasks have review notes. Preserve outputs/phase5 including r1 and the pinned Phase 4 inputs. No deployment or scheduling changes. Prioritise lock-time evidence and a prospective paired comparison if authorised.

## Historical Phase 4 checkpoint (19 December 2026)

The goal is an F1 intelligence platform with Fantasy performance as the primary measure.

- **Phase 1.** Findings are in docs/platform-phase1.html.
- **Phase 1.5.** Added the manual local swarm; see docs/local-swarm.md.
- **Phase 2.** Safeguarded the Fantasy Workbench and reproduced 5,682; see docs/platform-phase2.md.
- **Phase 3.** Set the current benchmark, **local_yield at 5,074 / 5,665 / 5,711**. This is Qwen4's opening value draft in scripts/p3_local.py; form_own (5,682) is the control. See docs/platform-phase3.md.

**Phase 4 is complete and consolidated.** Start with [docs/platform-phase4-final.md](docs/platform-phase4-final.md) and the [interactive dashboard](outputs/phase4-final/dashboard.html). Detail is in [4](docs/platform-phase4.md) (value tilt), [4B](docs/platform-phase4b.md) (decision-focused prediction) and [4C](docs/platform-phase4c.md) (chip planner).

- **No eligible improvement.** 34 primary challengers, 9 exploratory strategies, 15 nulls and 3 controls or references were replayed over 2024–2026. None beat 5,711 without losing 2024 or 2025 points.
- **ridge_rank is rejected.** It is the strongest 2026 score (5,885, +174) but lost 92 points in 2024 and 194 in 2025. +134 of its gain came from chip-timing differences, and its lineup-only gain was +6. Keep it for a prospective test only.
- **What we learned.** Better MAE did not mean more points. Chip timing dominates. Reserves and transfer restrictions lose. Final Fix was correctly unused in 2026: deadline-time proposals summed to −214 in hindsight. Budget-growth terms did not help.
- **Verification.**
  - Python passed 1,394 tests with 4 skips; JavaScript passed 63 of 63.
  - The fresh benchmark rerun was byte-identical (SHA-256 6137e839…). The fresh Phase 4B rerun matched all 1,136 decisions.
  - Independent scorers matched every audited total with 0 point discrepancies.
  - Poison tests found no look-ahead.
- **Status.** Nothing was promoted, deployed or activated, and the Session Forecast task is **Disabled**.

### Codex review

[Valuation review and prospective protocol](docs/phase4/valuation-review.md) · [Reviewed dashboard](outputs/phase4-review/dashboard.html)

Official 2026 rules confirm separate double and triple boosts and temporary Final Fix. The original 5,711 and 5,885 paths reproduce exactly. Reoptimising at archived inactive-driver quotes produces 5,632 and 5,875. Ridge ranking still loses in both earlier seasons. The 2024 Bearman price anomaly remains unresolved. Retain the original baseline and label alternatives as sensitivity checks. The independent audit verified all 426 decisions. Local queue reviews are closed. Session Forecast is disabled.

### Priorities proposed at the end of Phase 4

1. Obtain contemporaneous inactive sale prices before choosing a replacement baseline.
2. Run a prospective test at the next season opener: local_yield against form_own frozen, plus a pre-registered ridge_rank against form test with season-level chip valuation.
3. Build a post-qualifying race forecast for Final Fix, using grid and pace, evaluated on 2024–25 first.
4. Build a season-level chip-value model. Qwen4's noise-normalised Final Fix threshold, calibrated on 2024–25 only, is a candidate.

## Resume in Codex

1. Work in C:\code_project\f1-sim on branch claude/project-thread-vltp9a.
2. Read AGENTS.md, docs/local-workspace.md, this file and docs/platform-phase4-final.md.
3. Check what is uncommitted.
   - **Pre-existing modified tracked files (12), not from Phase 4.** These are the portable app, the fantasy services and strategy tests, joint_replay and the build scripts. Preserve them.
   - **Phase 4 files (all untracked).** Harnesses: scripts/p4_value.py, p4b_decision.py, p4b_metrics.py, p4c_chips.py, p4c_fixreport.py and p4_consolidate.py. Tests: tests/test_p4_value.py, test_p4b_decision.py and test_p4c_chips.py. Docs: docs/platform-phase4*.md and the briefs in docs/phase4/. Plus HANDOFF.md.
   - **Evidence is git-ignored and local only.** It lives in outputs/phase4, phase4b, phase4c and phase4-final. Back these up before any clean.
4. Nothing has been committed or pushed. Commit only when the user asks, and keep the Phase 4 files separate from the pre-existing work.
5. Validate:
   - `.\.venv\Scripts\python.exe -m pytest -q` should give 1,394 passed and 4 skipped.
   - `node --test tests/*.test.cjs` should give 63 passed.
6. To reproduce the headline numbers:
   - `python -m scripts.p3_local <new dir>` gives SHA-256 6137e839a516e23fd40f9b61f7a4753b9d4a1b06380e314a7738bbf299ce387d.
   - `python -m scripts.p4b_decision <new dir>`, then `python -m scripts.audit_fantasy_2026 <dir>/replay.json ridge_rank out.csv`, gives 5,885.
   - Each screen takes about 15–20 minutes with three workers.
7. Each harness aborts if its controls drift from the archived paths. Never relax those checks to make a run pass.
8. Local models are untrusted, so check every claim against the code. Qwen4 35B runs in LM Studio, and prompts must stay under about 3 KB for the runner's 240 s limit. Ollama hosts the Qwen2.5/3 models.
9. Do not enable the scheduled task, post to Discord, change live settings or touch frozen app_runs evidence. Phase 5 results supersede this historical plan.
