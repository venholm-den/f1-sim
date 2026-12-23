# Phase 1.5 | Local research and code review

Use [the restart guide](../HANDOFF.md) if a coding session ends. This manual worker stores assignments, answers and review decisions on this PC. It has no scheduled trigger. The forecast task stays disabled.

## Run a local review

In a separate PowerShell window, with the project virtual environment and local models installed, try one of these examples. Each run drains the jobs already queued when it starts. Keep the window open.

~~~powershell
Set-Location C:\code_project\f1-sim
.\swarm.ps1 models
.\swarm.ps1 swarm "Check the boundary validator for false passes" --file local_swarm/checks.py
.\swarm.ps1 run
.\swarm.ps1 status
~~~

Use the printed panel ID with **.\swarm.ps1 collect PANEL_ID**. The pstack swarm skill must be installed under ~/.codex/skills/swarm. Three reviewers cover failure cases, assumptions and acceptance tests. The GPU processes jobs sequentially. The combined file contains raw proposals. Reproduce each finding before accepting it.

For evidence questions, build an index with Ollama and Nomic Embed. Rebuild when the sources change. The example uses an idle Qwen4 already loaded in LM Studio.

~~~powershell
.\swarm.ps1 index docs/target57.md docs/early-race.md docs/coverage55.md docs/fantasy-strategy-centre.md
.\swarm.ps1 search "timed hybrid forecasts before lock"
.\swarm.ps1 add extract "Which 2026 rounds have timed hybrid forecasts and which have only supplemental driver coverage?" --context 2 --model qwen/qwen4-35b-a3b
.\swarm.ps1 run
.\swarm.ps1 status
~~~

Use --file for a known short source. Keep the complete prompt within 9,000 UTF-8 bytes. The default routes use Ollama Qwen 3B for summaries, 7B for extraction, Coder 14B for code and tests, Qwen3 14B for analysis and LM Studio Gemma for review. Prefer the explicit Qwen4 override for factual extraction. Qwen3.8 27B is an untested preloaded option.

## Verification and recovery

- Inspect outputs/local_swarm/dashboard.html and the generated HANDOFF.md in that directory. Status refreshes both. The database contains full prompts. Keep the directory private and use non-sensitive inputs only. LM Studio CLI prompts may be visible in process arguments.
- Use show ID to inspect an answer. Use resolve ID "reason" to record a decision. A reviewed job can be rejected. Its original status remains in the database.
- After interruption, run again. A second worker cannot own the same queue. An abandoned job is marked failed. Inspect it before retry ID, optionally with --model, then run. Create a fresh job for changed inputs.
- The verify command runs the runner tests and writes verification hashes. Code proposals get a syntax check only. A developer must review, apply and test any edits separately.
- Review ID previews a Claude request locally. Only review ID --approve HASH sends that preview to Claude Code. Check the entire preview first. There is no automatic cloud fallback. Claude has separate usage limits.

## Pilot results

One identical synthetic lock task per model. Each had to return two counterexamples in the correct shape. This measures one narrow behaviour. Timing includes provider overhead and can vary with model residency.

| Local model | Seconds | Result |
|---|---:|---|
| Qwen4 35B A3B | 27.18 | Passed both |
| Gemma 4 E4B | 38.87 | Passed both |
| Qwen2.5 3B | 3.36 | Extra nesting |
| Qwen2.5 7B | 4.12 | Missed future quote |
| Qwen2.5 Coder 14B | 12.08 | Extra nesting |
| Qwen3 14B | 17.06 | Missed future quote |

Reproduce with benchmark and benchmark --model qwen/qwen4-35b-a3b followed by run. Claude supplied valid examples on review. Two proposed validator defects from the local panel failed independent checks. No suggested guard removal was applied.

On the same retrieved evidence, 7B missed the six timed hybrids. Qwen4 correctly separated R17–22 from two driver-only supplements at R16 and R23. See [the coverage audit](coverage55.md). These results support source checks before using any model's conclusions. They do not establish forecast accuracy or a Fantasy points improvement.

The local pilot record under outputs/local_swarm includes audit.csv (12 queue entries), panel-4c776513.txt, regression.txt and verification JSON files. Four early local proposals and a separate Claude design review sit outside the queue. The full suite passed 1,339 tests with four skips and seven warnings. The final focused suite passed 36 tests including one added after the full run. The worker recovery drill preserved a stopped job and ran the next one once. Dashboard checks at 390 and 1440 pixels found all 12 answer links and no horizontal overflow.
