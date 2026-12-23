# Phase 9 • 20 December 2026

**Three variants passed the full test.** Recent error, coverage and its stress variant tied at 6,101 in the worst 2026 case and 16,855 in the lowest three-season total. The stress variant is a diagnostic, not a third independent approach. Prefer recent error for prospective testing because it compares actual forecast errors and is less dependent on how archives were collected. Keep the existing chip calendar.

[Interactive dashboard](../outputs/phase9/r2/dashboard.html) · [Leaderboard](../outputs/phase9/r2/leaderboard.csv) · [Round ledger](../outputs/phase9/r2/verified.csv) · [Chip effects](../outputs/phase9/r2/chips.csv) · [Local reviews](../outputs/phase9/reviews.csv) · [Claude proposal](../outputs/phase9/claude.md)

| Strategy | 2024 minimum | 2025 minimum | 2026 minimum | Shared drivers 2026 minimum | Lowest total |
|---|---:|---:|---:|---:|---:|
| Recent error | 5,020 | 5,734 | 6,101 | 6,141 | 16,855 |
| Coverage and stress variant | 5,020 | 5,734 | 6,101 | 6,123 | 16,855 |
| Phase 8 reserve | 4,982 | 5,394 | 6,101 | 6,123 | 16,477 |
| Recent error with predictive chips | 5,020 | 5,734 | 5,904 | 5,919 | 16,683 |
| Flexible value draft | 5,020 | 5,734 | 5,742 | 5,742 | 16,496 |

Recent error matched flexible value for both earlier years under each price. It scored 5,074 in 2024 using last active quotes, 5,020 under archive and 5,100 under continuity. The 2025 score was 5,734 throughout. The minimum three-season improvement against Phase 8 reserve was 378 points. The three-year sum at original prices was 16,909.

On the 2026 fallback weekends after the opener, recent error used flexible value in rounds 2–4 and 23 and Ridge pace in rounds 5–16. All three prices produced 6,101 with retrospective rosters and 6,141 with the shared-driver restriction. The 18-point improvement over coverage on the restricted path came entirely at Abu Dhabi. This is a sensitivity result. It does not prove that 6,141 was playable.

Repricing the current chip opportunities lowered the recent-error minimum by 197 points. It used Triple Boost in China and Limitless in Canada. Subsequent roster and timing changes outweighed the early gains. Gemma's alternative on coverage also missed the target, with a 5,935 minimum.

## Experiment design

Three controls and eleven experimental paths were tested on 24, 24 and 23 chronological weekends. Each policy ran with the original last-active quote, archived inactive listing and last quote plus its published change. The separate 2026 test removes HIR from the disputed round 19 shortlist and Final Fix, preserving the earlier trajectory and replanning later rounds. All control decisions must match the pinned Phase 8 paths exactly.

The full test requires more than 6,000 on both 2026 rosters under all three prices and at least the original value draft in 2024 and 2025 under each corresponding price. The flexible value draft is a second comparison. Strategies rank by pass, lowest 2026 score across both rosters and all prices, then lowest aggregate over the three original-roster seasons.

- Coverage chooses pace when previous fallback weekends outnumber timed weekends. Otherwise it uses flexible value. The stress variant relabels the first fallback as timed in the selector only.
- Recent error requires three paired observations in five rounds and a positive median improvement in slot-weighted asset MAE.
- Claude compares predicted baseline lineups after shrinking the pace advantage toward zero using prior timed coverage. It requires a 10% margin, halved on sprints.
- Qwen uses an eight-week window and defaults to value for short histories and sprints. Pace requires a timed majority and either perfect coverage or a fallback in the most recent two. The two-week interpretation was fixed before the replay.
- Chip variants reprice current Limitless and Triple Boost with the raw point forecast and up to six ordinary results, then reassign the remaining calendar. This separates spending penalties from the value of a temporary roster and extra multiplier. Gemma's separate experiment adds each chip's future gains divided by the current chip count.

All use the existing hybrid engine on timed weekends. Only six 2026 weekends had timed evidence. Both alternative valuations can share the same source. Scores are retrospective and do not verify actual team submissions or sale proceeds.

## 2027 readiness

[Capture guide](phase9-capture.md). Archived mode paired an official 2026 Abu Dhabi quote with a frozen FP3 forecast. A synthetic 2027 fixture checked 22 active drivers, one inactive listing and 11 constructors. Explicit refresh was tested with a local feed stub, including failed requests and deadline checks. No live request, scheduler or deployment change. Constructor prices and availability are included. Constructor point predictions and a sprint-specific prospective contract remain outside this workflow.

## Reproducibility

The initial run stopped when Limitless restored Sargeant after an inactive weekend. The corrected replay and independent price audit retain the last active quote and apply its published change once. Input archives remain unchanged. Use an unused directory and preserve the Phase 7 and 8 inputs.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.phase9 outputs/phase9/repeat
.\.venv\Scripts\python.exe -m scripts.phase9_report outputs/phase9/repeat
~~~

Independent checks reconciled 3,948 decisions including all price and roster variants. Browser verification covered 336 desktop and mobile ledger selections. The regression run passed 1,465 Python tests with four skips and 63 Node tests. After the inactive-driver correction, all 19 focused Phase 9 tests and the full season replays passed. Three Codex workers, Claude and nine local assignments contributed. No experimental policy was promoted.
