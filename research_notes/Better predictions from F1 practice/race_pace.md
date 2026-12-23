# Sustained practice pace and race prediction

## Which sessions provide useful sustained-run evidence?

### Takeaway

Build a distinct sustained-pace signal from all completed, comparable evidence. FP2 is the normal first place to look, while actual run programmes, weather and coverage determine the value of each session.

### Cited Findings

- McLaren race and performance engineers describe FP1 as a baseline and test session. The older guide describes qualifying simulation followed by a heavier-fuel race stint during the second session. The article is dated 2020 and its session lengths are historical. [Formula 1 interview with McLaren engineers](https://www.formula1.com/en/latest/article/the-insiders-guide-to-preparing-a-car-through-practice.5xWpgp8nsTh6PCowm7bDEE.5xWpgp8nsTh6PCowm7bDEE)
- Recent examples show why to identify run programmes directly. Williams reported aero-testing work in Austin FP1 and a normal programme in FP2, while Pirelli reported that an FP2 red flag at the 2026 Spanish GP reduced the number and length of long runs. Pirelli said teams focused primarily on race simulations in practice on Las Vegas qualifying day, when FP3 was the practice session. [Austin Friday team statements](https://www.formula1.com/en/latest/article/what-the-teams-said-friday-in-the-united-states-2026.1cMIRGYoxjaKQoBFIORCea) · [Madrid Friday team statements](https://www.formula1.com/en/latest/article/what-the-teams-said-friday-in-spain-2026.5aHeSY2obLIHzGc7uKcRtK) · [Las Vegas qualifying-day statements](https://www.formula1.com/en/latest/article/what-the-teams-said-qualifying-in-las-vegas-2026.3nVBux5Arj5K1MNogvg9j9.3nVBux5Arj5K1MNogvg9j9) · [Pirelli Las Vegas timetable](https://press.pirelli.com/the-night-time-challenge-of-las-vegas)
- At São Paulo in 2026, Pirelli reported that hotter FP1 was more prone to thermal degradation, whereas cooler, changeable FP2 conditions gave more favourable long-run performance and reduced overheating. Mexico’s Friday running also featured rapid surface evolution and Pirelli reported a C4–C5 pace gap of about 0.8 seconds that day, illustrating why compound and conditions should be matched rather than applying a universal offset. [São Paulo Friday team and Pirelli statements](https://www.formula1.com/en/latest/article/what-the-teams-said-friday-in-brazil-2026.4WPgQlfi6v476KUJTYZeFM) · [Pirelli Mexico Friday release](https://press.pirelli.com/leclerc-the-friday-benchmark-in-mexico-on-medium-and-soft/)
- FastF1 documents that tyre age includes laps recorded on used sets in other sessions. Its accuracy flag concerns correct lap timing synchronisation, while track-status codes and pit-in/out fields provide separate filters. These fields support matched cohorts and data-quality filtering, but a timing-accurate lap is not necessarily a race-pace push lap. [FastF1 timing data API](https://docs.fastf1.dev/api_reference/timing_data.html)

### Inferences

- FP1 should provide a modest update to prior team/driver pace only when the race driver ran an identifiable stint with enough contemporaneous peers. Retain programme, substitute, red-flag, and short-stint flags. A reserve driver’s laps may inform constructor or circuit evidence with wide uncertainty, never populate the race driver's personal pace directly.
- FP2 is the main first opportunity to estimate race-pace gaps. Compare sustained same-compound running near in time and at similar tyre age/temperature. FP3 should update the race-pace signal only when it adds genuinely matched sustained running. Keep a separate short-run qualifying signal. Evidence quality, not the session number alone, determines update strength.
- Weather/conditions mismatch calls for wider uncertainty or dry/wet separate branches; preserve the FP2 signal when FP3 contains mostly short runs. Keep all session inputs strictly before the relevant deadline, including sprint-weekend first scoring session.

### Gaps

- Public data does not identify actual fuel loads, intended test programme, engine modes, or full energy-deployment decisions for each lap. No retrieved primary study establishes a universally reliable weighting for FP1, FP2, and FP3 or a measured benefit of these proposed features for a pre-lock Fantasy lineup.

## How should the long-run model change?

### Takeaway

The existing candidate already has same-compound comparisons, robust trend estimation, and a confidence cap. Test a smaller change to evidence quality and partial pooling before fitting complex degradation dynamics.

### Cited Findings

- The existing matched-stint candidate uses five continuous clean laps, a 15-minute compound-matched comparison with as few as two drivers, robust slope/outlier handling and normalization to tyre age 10. Long-run confidence rises with lap count and caps at 0.65 because fuel is unobserved. The pool is currently expressed as relative gaps to the medians of each bucket and then a session-wide minimum. [Current matched-stint code](C:/code_project/f1-sim/src/long_run_pace.py) · [Accuracy experiment notes](C:/code_project/f1-sim/docs/accuracy-improvements.md#experimental-matched-stint-model)
- The internal comparator lost an offline trial on already inspected races: held-out aggregate finish-MAE plus top-10 Brier was 3.4% worse; the FP2 finish MAE comparison was 4.008 established versus 4.238 candidate over four races. The separate historical audit found matched-practice driver-row coverage FP1 51.9%, FP2 50.2%, FP3 22.9%. In that audit, adding FP2 to the same PRE form model yielded only a 0.017-place average improvement with an interval spanning zero. Adding practice to a qualifying anchor was worse. These comparisons are retrospective, use different eligible sample sets, and do not establish universal session quality. [Matched-stint benchmark](C:/code_project/f1-sim/docs/accuracy-improvements.md) · [Historical predictive factors](C:/code_project/f1-sim/docs/historical-predictive-factors.md)
- Cappello and Hoegh's 2025 preprint modelled fuel mass and latent tyre pace with pit-stop state resets. Its single-driver, single-race case beat ARIMA(2,1,2) at within-case lap-time prediction. They assumed a linear burn starting at 110 kg, explicitly not a FastF1 measurement. They report limited evidence for distinct hard/medium slopes and selected a mostly clear-air, no-SC race. It cannot validate short-practice fuel corrections or predict future race classification. [State-space tyre degradation preprint](https://arxiv.org/abs/2512.00640)
- Rohan and Farhan's 2026 study tested linear vs piecewise degradation on 2023 OpenF1 telemetry at seven circuits. BIC preferred linear for all 14 eligible circuit/compound combinations. Repeated cross-validation found stable piecewise improvements only for Monaco hard (3.0% MAE improvement) and Singapore hard (0.9%). This is a race-telemetry result, not a validation of modelling a tyre cliff from sparse practice runs. [Published circuit comparison](https://doi.org/10.1177/17543371261495643)
- Van Kesteren and Bergkamp's Bayesian rank-ordered-logit model separated driver, constructor and seasonal effects on 2014–21 F1 finishing orders. It supports using partial pooling as a modelling structure; its estimates are conditional on finishing and historical effect sizes do not transfer directly to 2026. [Authors' paper](https://arxiv.org/abs/2203.08489)

### Inferences

- First auditable race-pace candidate: compute robust like-for-like stint gaps, using tyre-age overlap rather than extrapolating a five-lap stint to age 10 beyond its data. Preserve compound allocation by circuit/year (do not compare different event-relative SOFT classes as identical), session elapsed time, track temperature/wetness, run/peer counts and residual dispersion. Prefer a robust weighted comparison over simulating precise fuel values. Remove obvious pit, flag, warm-up and preparation laps; optionally test traffic controls separately where timestamp-aligned gaps/position are reliable and treat missing traffic coverage as unknown.
- Diagnose peer overlap before trusting the field ordering. Comparing A/B only against each other with one compound/time cell and C/D only against each other in a disconnected cell does not reveal A versus C pace. Consider robust, weighted pairwise differences or a regularized session-by-time-by-compound offset model with a shared pre-weekend driver/constructor prior; shrink disconnected or weakly matched drivers to the prior and report weighting/overlap explicitly. Count effective independent stints or comparison windows, since laps in one stint are correlated. A two-car same-team comparison can carry some signal but should not dominate an all-field order.
- One practical signed update is `posterior gap = prior gap + weight × (practice gap - prior gap)`, with the weight learned development-only from out-of-sample error for evidence quality and capped/tempered when FP stages reuse the same drivers, telemetry conditions and setup. Run an ablation that only changes the race-pace input and leaves qualifying, retirement, pit/strategy and other simulation components fixed. Test whether accumulated FP1→FP2→FP3 evidence adds value vs production and FP2-only on the same roster and rounds.
- Treat slopes as observed stint trends and use them mainly for uncertainty or strategy diagnostics until a standalone trial says otherwise. Fuel burn, tyre age, track evolution and management are confounded. The repo's separate Q-only audit favoured disabling direct tyre-degradation and derived long-run time-loss terms in inspected races, a reminder to avoid feeding the same effect both into corrected pace and a second race-time multiplier. [Q model audit summary](C:/code_project/f1-sim/docs/accuracy-improvements.md)

### Gaps

- We have not measured training-data coverage by number of separate runs, same-tyre-age overlap, peer-graph connectedness, temperature mismatch or unknown traffic. That inventory is a cheap first discriminator between data problems and model limitations. There is no validated weighting formula or recommended universal minimum for this candidate.

## How should 2026 results change priors and validation?

### Takeaway

Use older data to stabilize weakly identified coefficients, fit race-pace updates conservatively and require evidence on recent regulation-era events before deployment.

### Cited Findings

- Pirelli describes new C1–C5 tyre formulations with more consistent/wider gaps, smaller dimensions, and tread widths reduced 25 mm front and 30 mm rear for 2026. FIA's post-opening-round refinements also modified permitted recharge and the race energy-deployment/boost regime, with alternate lower energy limits applicable to additional circuits. Historic tyre labels and operating conditions do not imply identical behaviour across eras or circuits. [Pirelli 2026 tyre release](https://press.pirelli.com/pirelli-reveals-2026-f1-tyres-a-fresh-logo-design-and-new-compounds/) · [FIA 2026 refinements](https://www.fia.com/news/refinements-2026-fia-formula-1-regulations-agreed-all-stakeholders)
- The local prospective ensemble has PRE/FP2/Q registered arms; FP1 and FP3 practice is collected but excluded from the fitted FP2-only component, and inputs must precede the archived forecast and qualifying. An FP1/FP3 arm needs a new versioned suite rather than swapping inputs into the enabled blend. [Prospective practice trial protocol](C:/code_project/f1-sim/docs/prospective-prediction-trials.md)

### Inferences

- Walk forward by whole races, group standard and Sprint weekend evidence separately, compare all variants on matched circuits/rosters/cutoffs, publish 2026-only results and earlier-era sensitivity separately, and show missing-data fallback rate alongside effect sizes. Old tyre/power-unit coefficients are weak priors, not direct defaults. Separate clean-race relative pace validation (diagnostic, observed outcome only) from official finish/Fantasy decision validation. The latter is the actual promotion criterion and must still include incident and retirement effects.
- Hold the grid sampling and other shadow arms constant when testing long-run inputs, and use qualifying/grid RPS, race distribution calibration and net held-lineup Fantasy points to locate benefits. Resample by race and reserve future races. Qatar/Abu Dhabi are useful clean operational captures, far too few for model promotion.

### Gaps

- No published model found gives reliable pre-lock FP1/FP2/FP3 gains across the 2026 ruleset. The proposed features and era weights are hypotheses to test on pinned local evidence.
