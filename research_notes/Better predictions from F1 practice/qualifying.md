# Using practice to predict qualifying and the grid

## What do FP1, FP2 and FP3 tell us about qualifying?

### Takeaway

FP3 is often the strongest raw qualifying proxy. A clean short run on representative tyres and in comparable conditions is more useful than its session label alone.

### Cited Findings

- Formula 1’s feature with then-McLaren engineer Andrew Jarvis and Lando Norris describes FP1 setup checks, a typical FP2 low-fuel qualifying simulation followed by a fuelled race stint, and FP3 as the final opportunity for minor setup changes. These are customary programmes. [Formula 1 practice engineering](https://www.formula1.com/en/latest/article/the-insiders-guide-to-preparing-a-car-through-practice.5xWpgp8nsTh6PCowm7bDEE.5xWpgp8nsTh6PCowm7bDEE)
- Racing Bulls’ racing director at Bahrain in 2025 said FP1 approached 50°C track temperature and that warmer FP3 would again differ from qualifying under lights. Its vehicle performance lead reported a similar day-to-evening limitation at Abu Dhabi in 2025. These are first-hand examples of FP2 potentially providing a closer environmental match to qualifying than FP3. [Bahrain team comments](https://www.formula1.com/en/latest/article/practice-debrief-are-mclaren-really-on-another-planet-in-the-bahrain-desert.557RxJ1Efir0tseGjKv0O1) [Abu Dhabi team comments](https://www.formula1.com/en/latest/article/what-the-teams-said-qualifying-in-abu-dhabi-2025.1B9J8FpsGWcaVPFRGvMwcu)
- At Monza FP3 in 2026, Formula 1 reported fresh-soft closing laps, Russell reporting traffic, and Williams deliberately using Albon to tow Sainz. Russell led FP3 and Gasly ultimately took qualifying pole. [2026 Italian GP FP3](https://www.formula1.com/en/latest/article/fp3-russell-goes-fastest-from-hamilton-and-verstappen-in-final-italy-practice.6i9o4gazCqUo3UtLVRgoe8.6i9o4gazCqUo3UtLVRgoe8) [2026 Italian GP qualifying](https://www.formula1.com/en/latest/article/gasly-charges-to-sensational-maiden-f1-pole-at-monza-over-george-russell-and-oscar-piastri.4CKkkbvgmqL04dxwkDLrad)
- Weissbock and Mills report pooled Spearman correlations of .757 for FP3 position versus qualifying and .629/.674/.676 for FP1/FP2/FP3 versus race finish in their 2010–2023 top-20 comparison. The complete-weekend sample excludes sprint races, disrupted weekends and driver changes, and the paper reports substantial cross-stage collinearity. These historical associations do not estimate incremental FP3 versus an FP1+FP2 forecast or out-of-sample Fantasy uplift. [Results table and data exclusions](https://arxiv.org/abs/2507.10966)
- The 2026 FIA sporting regulations give standard format FP1/FP2/FP3 and the alternative format one FP1 ahead of Sprint Qualifying. The practice classifications use each driver’s fastest lap. [FIA Section B, B2.1–B2.2](https://www.fia.com/system/files/documents/fia_2026_f1_regulations_-_section_b_sporting_-_iss_06_-_2026-04-28.pdf)

### Inferences

- After FP1, shrink toward a strictly prior driver/team and circuit baseline. A reserve driver can inform the car/team component, with uncertainty, without inheriting the race driver’s identity or prior. Record missing clean attempts as missing evidence.
- After FP2, update short runs and long runs independently. After FP3, update qualifying confidence where clean push laps exist, carrying forward earlier evidence where it matches conditions better or FP3 is sparse. Keep conventional FP1 and Sprint FP1 as distinct validation groups.

### Gaps

- Public timing has no trustworthy direct measure of fuel load, exact power/energy mode, tyre temperature or programme intent. No cited evidence establishes one transferable weighting across drivers, weekends and regulatory eras.

## What prediction method has public evidence?

### Takeaway

Fit a small practice-to-qualifying model first. Track the quality and availability of the laps, and evaluate qualifying order separately from lap-time error.

### Cited Findings

- The AWS/F1 team modelled the correction from the fastest practice lap to qualifying using team, driver, circuit and weather. Training used 2014–2019 and excluded wet practice or qualifying. Its specific 2020 test illustrated Austria, Hungary and Great Britain, excluding a wet Hungary FP2. The table gives raw FP2/FP3 qualifying lap-time MAE of 1.544/0.949 s and XGBoost MAE of 0.472/0.297 s. Top-weighted rank metric RDCG was 0.92/0.95 raw and 0.91/0.95 with XGBoost, illustrating that time gains can leave rank quality flat. [AWS/F1 technical case study](https://aws.amazon.com/blogs/machine-learning/predicting-qualification-ranking-based-on-practice-session-performance-for-formula-1-grand-prix/)
- Independent Apex Pulse documents a 44-conventional-weekend 2023–2025 experiment, 39 completed walk-forward folds, checkpoint-specific features, robust-practice and linear baselines, and held-out comparisons. Its self-reported season-aware results vary by split, and its stricter event-by-event replay was more conservative than the season-held-out comparison. Treat as implementation precedent. [Apex Pulse implementation and results](https://github.com/matteosgobba/apex-pulse)
- FastF1 exposes event-relative compound names, tyre life that includes prior running on reused sets, fresh-tyre flag, stint and lap timing, pit laps and deleted laps when race control messages are loaded. IsAccurate can still include yellow conditions. Position on practice lap records is unavailable, so practice rank must be calculated from accepted times or read from official session classification. [FastF1 timing-data source documentation](https://github.com/theOehrly/Fast-F1/blob/main/docs/api_reference/timing_data.rst)
- Our prospective package collects practices through the cutoff but its fitted stage blend is FP2-only. The core model caps current-session contribution at 0.10/0.18/0.22 after FP1/FP2/FP3 before quality discount. Existing archive qualifying-anchored findings are cautious once qualifying is already known. [Prospective stages and data collection](C:/code_project/f1-sim/docs/prospective-prediction-trials.md:39) [Current session weights](C:/code_project/f1-sim/src/model.py:10) [Prior historical factors](C:/code_project/f1-sim/docs/historical-predictive-factors.md:98)

### Inferences

- First candidate: detect usable short runs from stint length, pit-in/out, deletion, flags, compound and tyre age. Compare raw best lap with the median of the best 2–3 clean laps where enough attempts exist, same-compound closely timed peer/teammate gaps, viable attempt count, and spread. Preserve whether a single lap drives the estimate. A labelled Soft is relative to the event; include the actual nominated compound in cross-event effects where reliable.
- Fit stage-specific ridge or partial pooling on percentage gaps against a prior team/driver baseline. Allow condition match and exposure to affect priors and uncertainty. Consider straight-specific proximity or abnormal speed as tow/traffic flags in a later variant. FastF1’s computed distance to the car ahead may include cars in the pit lane. [FastF1 telemetry source](https://github.com/theOehrly/Fast-F1/blob/main/fastf1/core.py)
- Compare PRE, FP1, FP1+FP2, FP1+FP2+FP3 and FP3-only. Hold a whole weekend out, fit on earlier weekends and run paired tests first on common evidence. Report usable-on-time coverage as a separate operational metric.

### Gaps

- The public tests do not establish race or Fantasy gains in our simulator. Existing FP2 coefficients cannot be assumed valid for FP1/FP3.

## How should the output become a probabilistic grid?

### Takeaway

Estimate uncertainty in each driver’s qualifying pace and sample a coherent field order. Keep qualifying classification separate from the final starting grid for penalty logic and Fantasy scoring.

### Cited Findings

- AWS/F1 generated ranking samples using posterior uncertainty in qualifying times and highlighted that close drivers can plausibly swap. [AWS/F1 posterior example](https://aws.amazon.com/blogs/machine-learning/predicting-qualification-ranking-based-on-practice-session-performance-for-formula-1-grand-prix/)
- Existing F1 Sim grid sampling sorts noisy pace ranks using a fixed position spread and applies announced penalties to each resulting grid. Existing audit notes explain why the qualifying target needs an explicit policy for no-time, unclassified, DSQ and omitted drivers. [Existing sampler](C:/code_project/f1-sim/src/grid_penalties.py:89) [Qualifying label audit](C:/code_project/f1-sim/docs/qualifying-pace-followup.md:45)

### Inferences

- Compare fixed grid, current fixed-spread sampler and a qualifying time-gap model with a calibrated residual scale. Joint draws with optional shared team effects and independent driver components yield full permutations when sorted. Widen spreads with sparse clean attempts, unmatched compounds, rain transitions or weak practice-to-Q condition matches. Apply only penalties verified before the forecast cutoff, after sampling qualifying order.
- Evaluate qualifying rank MAE, pole/Q3/top-ten probability calibration and interval coverage. Consider complete Q1 time gaps as a same-phase pace target. Keep final qualifying classification for settlement; fastest laps taken from different phases mix progression with grip and track evolution. Continue strict accounting for no-time/DQ, with any partial ranking test declared separately.
- Feed each sampled grid and the independently estimated race pace into the same simulator for hold/transfer/boost scoring. Freeze observed input availability and compare official Fantasy outcomes at the same pre-lock prices.

### Gaps

- No direct evidence yet that calibrated time-gap sampling beats the existing position sampler in this codebase. Test calibration, availability and lineup utility prospectively before deployment.
