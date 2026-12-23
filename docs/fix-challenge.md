# Final Fix exercise thresholds

The adaptive opening strategy reached **5,432** in the 2026 replay with five points of extra required gain. The advantage over 5,418 was entirely a single avoided Hungarian GP swap. All 23 original pre-lock lineups stayed the same. The standard planner estimated +14.16 for Leclerc to Hamilton after qualifying against a reserve of 12. The swap actually lost 14 points on race day.

| Exercise rule | 2024 | 2025 | 2026 | Total |
|---|---:|---:|---:|---:|
| Original reserve | 4,683 | 5,189 | 5,418 | 15,290 |
| Half reserve | 4,692 | 5,166 | 5,418 | 15,276 |
| Decay reserve over final six rounds | 4,683 | 5,179 | 5,418 | 15,280 |
| Reserve +5 | 4,701 | 5,180 | 5,432 | 15,313 |
| Reserve +10 | 4,701 | 5,180 | 5,432 | 15,313 |
| Always decline | 4,701 | 5,180 | 5,432 | 15,313 |

The pre-lock calendar still values the opportunity to play Final Fix in all six policies. Only the post-qualifying exercise decision changes. Each swap requires estimated gain strictly above the adjusted reserve. The decay multiplier is the number of weekends remaining after this one divided by six, capped at one. Eligibility, timing and the underlying gain estimates follow the original replay.

Neither added buffer triggered a swap across the three seasons. Against control this avoided an 18-point loss in 2024 and missed a nine-point gain in 2025. The sample cannot distinguish either buffer from simply declining every swap. The Hungarian loss was already known before this investigation, so these are exploratory results. Test +5 prospectively alongside the standard rule before drawing conclusions about performance.

The control matched all 71 archived adaptive opening decisions. The independent scorer checked all 138 policy-rounds for 2026. The audit and [timing caveats](audit-fantasy-2026.md) still apply. Reproduce from the repository root using a fresh output folder.

```powershell
.\.venv\Scripts\python.exe -m scripts.fix_challenge outputs/fix_challenge/check
.\.venv\Scripts\python.exe -m pytest -q tests/test_fix_challenge.py
```
