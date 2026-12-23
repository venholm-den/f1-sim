"""Were Final Fix opportunities available on a path, using only information at each deadline?

Reads fixlog.json (deadline-time assessments) and evaluates each proposal afterwards with hindsight race
points. Hindsight never feeds back into a decision.
"""
import argparse
import json
from pathlib import Path

import pandas as pd

from scripts import dynamic_chips as d


def race_points(year):
    data, market, _ = d.read_market(Path.cwd(), year)
    return {n: {c: r["race_points"] for c, r in d.outcomes(data, n, d.active(market[n])).items()} for n in market}


def run(folder, policy, output):
    log = [r for r in json.loads((folder / "fixlog.json").read_bytes()) if r["policy"] == policy]
    rows = {(r["year"], r["round"]): r for r in json.loads((folder / "replay.json").read_bytes())["decisions"]
            if r["policy"] == policy}
    races = {y: race_points(y) for y in {r["year"] for r in log}}
    out = []
    for r in log:
        row = rows[(r["year"], r["round"])]
        hindsight = None
        if r["incoming"]:
            race = races[r["year"]][r["round"]]
            mult = 2 if r["outgoing"] == row["lineup"]["boost"] else 1
            hindsight = (race.get(r["incoming"], 0.) - race.get(r["outgoing"], 0.)) * mult
        out.append(dict(r, boost=row["lineup"]["boost"], fired=bool(row["fix"]), hindsight=hindsight))
    frame = pd.DataFrame(out).sort_values(["year", "round"])
    output.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(output, index=False)
    lines = [f"Final Fix assessments on the {policy} path ({folder})"]
    for year, g in frame.groupby("year"):
        prop = g[g.incoming.notna()]
        lines.append(f"{year}: legal weekends assessed {len(g)}, timing-eligible {int(g.timing_ok.sum())}, "
                     f"improving swap proposed {len(prop)}, fired {int(g.fired.sum())}")
        for t in (17, 12, 5, 0):
            hit = prop[prop.expected > t]
            lines.append(f"   expected > {t:>2}: {len(hit):2} weekends, hindsight sum {hit.hindsight.sum():7.1f}, "
                         f"positive {int((hit.hindsight > 0).sum())}")
        best = prop.sort_values("expected", ascending=False).head(3)
        for _, b in best.iterrows():
            lines.append(f"   R{b['round']}: {b.outgoing}->{b.incoming} expected {b.expected:.1f} vs threshold "
                         f"{b.threshold}, hindsight {b.hindsight:+.0f}")
    text = "\n".join(lines)
    output.with_suffix(".txt").write_text(text + "\n", encoding="utf8")
    print(text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--policy", default="local_yield")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    run(args.folder, args.policy, args.output or args.folder / f"fix-{args.policy}.csv")
