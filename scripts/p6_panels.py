"""Read-only evidence panels for the offline Phase 6 report."""
from html import escape
from pathlib import Path

import pandas as pd


def panels(folder):
    source = Path("outputs/phase6")
    shadow = pd.read_csv(source / "shadow.csv")
    prices = pd.read_csv(source / "prices.csv")
    gaps = pd.read_csv(source / "gap.csv").fillna("")
    results = pd.read_csv(folder / "boost.csv")
    rows = []
    for year in (2024, 2025, 2026):
        for market in ("drivers", "constructors"):
            part = shadow[(shadow.year == year) & (shadow.market == market)]
            raw = part[part.policy == "ridge_rank"]
            corrected = part[part.policy == "ridge_rank_pace"]
            moves = prices[(prices.year == year) & (prices.market == market)]
            rows.append(f"<tr><td>{year} · {market}</td><td>{len(raw)}</td>"
                        f"<td>{raw.mae.mean():.2f}</td><td>{corrected.mae.mean():.2f}</td>"
                        f"<td>{raw.rho.mean():.3f} → {corrected.rho.mean():.3f}</td>"
                        f"<td>{moves.flat_error.mean():.3f}</td><td>{moves.error.mean():.3f}</td></tr>")
    comparisons = pd.read_csv(folder / "paired.csv")
    paths = []
    for r in comparisons.sort_values(["year", "net"], ascending=False).itertuples():
        paths.append(f"<tr><td>{r.year} · {escape(r.policy)}</td><td>{escape(r.reference)}</td>"
                     f"<td>{r.final_budget_delta:+.1f}</td><td>{r.roster_including_protection:+g}</td>"
                     f"<td>{r.bonuses:+g}</td><td>{r.fees:+g}</td><td>{r.final_fix:+g}</td>"
                     f"<td>{r.net:+g}</td><td>{r.without_best:+g}</td></tr>")
    gap_rows = []
    for r in gaps.itertuples():
        gap_rows.append(f"<tr><td>R{r.round} {escape(r.event)}</td><td>{int(r.net)}</td>"
                        f"<td>{escape(r.best_double_triple or '—')}</td><td>+{r.captain_gain}</td>"
                        f"<td>{escape(r.move or '—')}</td><td>+{r.transfer_gain}</td></tr>")
    pace_gap = pd.read_csv(folder / "pace_gap.csv")
    tilt = results[(results.year == 2026) & (results.policy == "equal_mean")]
    best = pace_gap.loc[pace_gap.captain_gain.idxmax()]
    return f"""
<h2>What changed the score?</h2>
<details><summary>Compare each change with its starting strategy</summary>
<p>Budget is the amount available before the final round, in millions. Roster includes No Negative protection.
The last column removes the strongest weekend gain while leaving later decisions unchanged.</p>
<div class=scroll><table><thead><tr><th>Strategy</th><th>Reference</th><th>Δ Budget</th><th>Roster</th>
<th>Bonuses</th><th>Fees</th><th>Fix</th><th>Δ Total</th><th>Without best</th></tr></thead>
<tbody>{''.join(paths)}</tbody></table></div></details>
<h2>Forecast accuracy across 68 weekends</h2>
<p>Each model predicted every weekend after the opener, including rounds where the season replay used a timed forecast.
Lower absolute error is better. Higher rank correlation means the predicted order was closer.
Price errors are in millions and omit the finale.</p>
<div class=scroll><table><thead><tr><th>Season · market</th><th>Rounds</th><th>Ridge error</th>
<th>With pace</th><th>Rank correlation</th><th>Flat price error</th><th>Growth error</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>
<h2>Where Ridge left points in 2026</h2>
<p>Perfect double and triple boost choices could have added {int(gaps.captain_gain.sum())} points to the original
5,885. Claude’s forecast rule changed {(tilt.mean_pick != tilt.tilt_pick).sum()} of {len(tilt)} eligible
double boosts on equal-mean squads for {int(tilt.delta.sum()):+d} points versus choosing the highest mean.</p>
<p>On the separate Ridge plus pace path, perfect boosts would add {int(pace_gap.captain_gain.sum())} points.
The largest opportunity was {escape(best.event)} (+{int(best.captain_gain)}). These picks use race results.</p>
<details><summary>Explore all 23 original Ridge hindsight comparisons</summary>
<p>Each alternative starts from the original lineup. Substitutions include fees and ignore later roster effects.
The two opportunities overlap. Never add them to estimate an achievable score.</p>
<div class=scroll><table><thead><tr><th>Weekend</th><th>Ridge</th><th>Double / triple</th>
<th>Boost gain</th><th>Single change</th><th>Swap gain</th></tr></thead><tbody>{''.join(gap_rows)}</tbody></table></div>
</details>"""
