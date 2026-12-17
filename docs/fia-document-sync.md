# FIA index refresh and verified grid inputs

`scripts.auto_forecast` refreshes FIA documents before checking forecast eligibility, including when a forecast for the session already exists. The deployed hourly task uses the separately sealed runtime described in [protected-forecast-runtime.md](protected-forecast-runtime.md); checkout changes require a new versioned rollout to reach that task. `--check-only` does not refresh or post. The collector shares the Simulation Centre workspace lock and isolates collection failures from forecasting and post-race scoring.

Local opt-in configuration is `config/fia_sync.json` (ignored); copy `config/fia_sync.example.json` on another machine. This PC is enabled with an existing bundled Python containing pdfplumber. No packages are installed at runtime. Local pdfplumber or the configured layout-aware worker takes precedence over the basic pypdf fallback. A failed configured worker is reported for review rather than silently downgraded; a missing worker permits the basic fallback, whose layout limitations remain subject to full-grid validation.

Normal checks are hourly, with a ten-minute partial/failure throttle and a maximum of 24 PDFs / 100 seconds of enrichment per pass. The season landing page supplies the latest event. Grids are rechecked on every due pass; unchanged other PDFs are checked again after six hours. Unprocessed documents take priority over already-attempted documents so repeated failures cannot starve the queue. A quiet offseason still performs a bounded check. For a new season, the collector looks up the exact year in the official championship selector. It preserves the previous index while the new season link is missing or ambiguous.

If mapping is blocked by a missing same-event roster, the PDF and extracted text are still retained as `waiting_for_roster`. Forecast automation retries collection once after loading the eligible session and before selecting a grid or freezing a forecast. The cutoff advances after that retry so newly observed evidence can qualify. This does not fetch race results, rerun a frozen forecast or deliver a report twice.

Refresh reports distinguish `completed`, `partial` and `failed`. Unresolved extraction and queued documents set `requires_review` and surface as optional automation-health warnings, including on throttled checks. Explicit decisions without a grid sanction are `not_applicable`; they do not create false extraction failures. The desktop data-source check warns when the latest published race grid has not been verified, while keeping its document preview available.

Manual refresh, without Discord:

```powershell
.\.venv\Scripts\python.exe -m scripts.refresh_fia_documents --year 2026
```

Add `--all-events` to scan the season's event listings; PDF enrichment remains bounded. This does not promise that every historical PDF will be decoded in one run. Past season metadata is retained when refreshing the current event.

Each capture under `data/fia_documents/captures` retains the listing, index before/after, and report. PDFs and extracted JSON are content-addressed under `data/fia_documents/cache`. CSV replacement is atomic. `sync_state.json` records the last attempt and per-document outcomes. Raw evidence, unsupported layouts, and missing identities remain available for review.

## Extraction and model use

- Complete race grids require names and car numbers to match the same event's cached pre-race roster. No future race result is loaded to establish identity.
- Staggered columns, explicit pit-lane sections, withdrawals, and optional entry-list abbreviations are supported. Car-number superscripts are removed only when PDF geometry verifies the smaller raised digits; arbitrary numbers are never truncated to fit a roster.
- Sanctions come from the explicit **Decision** field or grid footnotes. Narrative reasons and summons do not impose a sanction. “No penalty” is retained as a decision, not counted as a race grid penalty. Sprint targets are kept separate.
- The development extractor also accepts spelled-out drops from one to ten in explicit sanction wording. Penalty points remain separate. Unsupported compound amounts are retained for review rather than read as their final word.
- A numeric drop is not added to qualifying position. The FIA's complete published grid determines placement, including large penalties and multiple penalised drivers. Grouped and aggregate grid footnotes repeat decisions rather than adding extra drops. Original decisions are preferred when they cover the total; otherwise a later published grid summary replaces its incomplete earlier components. Later decisions remain separate.
- Every live context requires both publication and first-observation timestamps before the run cutoff. Undated, recalled, incomplete, or ambiguous revisions are excluded. A newer unsupported grid blocks fallback to an older grid. Historical replay cannot use documents first captured today as if they had been captured before that race.
- A grid must match the complete model roster before it overrides qualifying. Pit-lane entrants are approximated behind the last grid starter by the current simulation; a dedicated pit-lane time-loss model is still needed. Withdrawals are extracted explicitly but are not applied to a simulator that has no DNS model; grid selection falls back and the raw status remains in the FIA context.
- Decisions recorded before a complete revised grid are explanatory evidence only. Carry-over penalties to another event are not guessed. They take effect through that event's official grid.

`fia_context.json` records the exact cutoff and selected evidence. New automated snapshots include and hash this packet. Driver explanations include available FIA decision text and flag sanctions whose placement has not yet been confirmed.

An existing frozen forecast is never rewritten. Before reusing a completed
session, automation now compares its saved grid with the latest complete,
publication-aware FIA race grid for the exact roster. A changed starting order
or pit-lane status before race start creates a separate forecast with a fresh
cutoff and a link to the superseded run. The completed revision must prove that
every driver used the promised FIA grid. An unchanged order does not rerun.
Incomplete, unsupported, post-race or roster-mismatched grids do not trigger
revisions. The normal opt-in delivery policy still applies; delivery receipts
on prior forecasts are preserved. `--check-only` reports `grid_update_ready`
without creating a run or posting.

Desktop results warn when a newer verified grid differs from the saved forecast.
They do not silently combine updated grid labels with old probabilities. The
tyre page labels a revised run's positions as FIA grid, and Follow PC runs picks
up the new completed revision. Older executables require the new build.

## Sprint Fantasy grid

Before the verified F1 Fantasy team lock, a complete FIA Sprint starting grid takes priority over Sprint Qualifying and the FP1 projection. Both the listing publication and the verified PDF capture must be available by the forecast cutoff. A grid first verified at or after lock cannot change the pre-lock decision. The official Fantasy schedule identifies the deadline for the exact event.

The model uses the FIA's numbered starting positions, which already incorporate grid drops. Explicit pit-lane starters count from behind the last numbered starter for Fantasy position changes. The Sprint simulation approximates their time loss and uses driver codes to order multiple pit-lane starters. A recall, incomplete revision, or newer verified Sprint grid sanction without a confirmed grid sends the forecast back to Sprint Qualifying or FP1. The FIA Sprint grid only affects the Sprint portion of the weekend simulation.

## Desktop reference updates

The updated desktop app merges the PC checkout's FIA index into its managed AppData index while **Follow PC runs** is enabled, even when no new forecast has completed. It checks on the normal 15-second PC poll, before previews and before manual simulations. The PC collector still determines when new FIA publications are fetched.

Each replacement preserves the previous CSV under `data/fia_documents/sync_backups` and records a receipt in `outputs/fia_reference_sync.json`. Additional local document rows are retained. Custom source paths and files with custom columns are left untouched, and disabling Follow PC runs stops the merge.

The FIA preview sorts all records by parsed publication time, newest first, before pagination; undated records appear last. Publication date is the first visible column. Manual reloads and newly synchronized data return the FIA preview to page one; routine background validation preserves the current page.

## Validation on 11 October 2026

The current Singapore refresh added 73 listings and extracted all 22 grid drivers and 22 entry-list drivers. The published grid includes Russell in P21 and the explicit decision records a 40-place drop. The Sprint pit-lane decision for Sainz is not a Sunday grid adjustment.

On the same 100 saved historical PDFs, the previous extractor accepted 80 and the revised extractor accepted 88. Grid rows increased from 1,016 to 1,206. That October replay excluded nine Sprint grids and quarantined three documents. Its outputs are under `outputs/fia_refresh/20261011/historical_reparse_v2`.

## Validation on 21 November 2026

Las Vegas documents 16-20 contain five grid drops: Piastri 10, Antonelli 5, Sainz 10, Stroll 10 and Bearman 35. The basic pypdf reader merged driver/team lines in document 49 and retained superscript digits in the entry list; the configured worker decoded both successfully. A manual checkout refresh extracted the complete 22-driver provisional grid, 22 entries and five distinct penalties with zero unresolved documents. The managed desktop index synchronized those rows. This is collection evidence, not a rewritten forecast or a predictive-accuracy result.

The recorded grid fixture at `tests/fixtures/fia/las_vegas_2026_grid.json` preserves the source URL and PDF hash. Regression cases cover parser preference, missing-roster recovery before freeze, observation cutoffs, bounded-queue progress, partial-health warnings, visible incomplete grids, written-number sanctions and grouped/aggregate deduplication.

The 21 November rollout uses protected runtime `C:\code_project\f1-sim-runtimes\20261121-fia-r1` and desktop package `dist/RaceWorkbench-20261121-fia-r1`. The successor four-arm suite is `dc043aa6979a3a420f4034ffc0774214b2856ed5f9d979b55dba7823681fdb25`; its 133 inspected races include previously scored São Paulo outcomes. The same arms, seeds, budgets and promotion gates are retained, with zero scored race-stages at registration. The predecessor suite and runtime remain intact. Task routing changed without changing the hourly trigger, 100,000 simulation count, delivery options or task principal. Evidence and rollback records are under `outputs/fia_rollout/20261121-fia-r1`.

The packaged executable was checked through native startup, an isolated 22-driver forecast using the corrected grid, data-source APIs (including warning previews), early-scoring rejection and rejection of a non-Discord webhook without network delivery. The old generic smoke script still expects a loopback webhook to be accepted and is incompatible with the current Discord-only URL validator; the rollout acceptance record documents that limitation. No clean-machine test or manual Discord post was performed.
