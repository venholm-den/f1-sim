"""Isolate each pre-lock multiplier rule on the frozen Ridge pace squads."""
import json
from pathlib import Path

import pandas as pd

from scripts import phase7 as p


def simulate():
    engine = p.engine
    if engine.u.digest(p.BASE) != p.PIN:
        raise ValueError("Reference drift")
    evidence, pins = engine.u.archive(p.eb55.ADAPTIVE)
    rows = {(r["year"],r["round"]):r for r in json.loads(p.BASE.read_bytes())["decisions"]
            if r["policy"] == p.PACE}
    weights = p.weight55.train()
    ledger = []
    for year in (2024, 2025, 2026):
        raw, market, pin = engine.d.read_market(Path.cwd(), year)
        old, previous, old_pin = engine.d.read_market(Path.cwd(), year-1)
        if (pin, old_pin) != (pins[str(year)], pins[str(year-1)]):
            raise ValueError("Market drift")
        prior = [engine.d.outcomes(old,n,engine.d.active(previous[n])) for n in sorted(previous)]
        events = {int(e["roundNumber"]):e for e in raw["races"]}
        predictions = {}
        for rnd, event in sorted(events.items()):
            row = rows[year,rnd]
            team = row["lineup"]
            field = engine.d.active(market[rnd])
            if row["timing"] == "timed":
                quote = [{k:a[k] for k in ("season","round","asset_id","asset_type","code","price")} for a in field]
                calendar = [{k:events[n][k] for k in ("name","sprint")}
                            for n in range(rnd,min(rnd+3,len(events)+1))]
                plans = engine.u.estimates(quote,[a for r in prior for a in r.values()],calendar,
                                           evidence[year,rnd],arms=engine.u.ARMS)
                reference = engine.u.form(quote,prior,calendar[0])
                models = dict(equal=plans["direct"],direct=plans["control"],
                              form=[reference[0], *plans["direct"][1:]])
                week = p.challenge57.joint(models,weights,year,rnd)["equal"][0]
            else:
                week = row["projection"]
            predictions[rnd] = {a["code"]:a["points"] for a in week["drivers"]}
            selections = {}
            if rnd > 1 and team["chip"] != "autopilot":
                for method in ("median","claude","qwen"):
                    selections[method] = p.select(method,team,dict(week,season=year,round=rnd),
                                                  prior,event["sprint"],row["held_boost"],predictions)
            actual = engine.d.outcomes(raw,rnd,field)
            prior.append(actual)
            if row["fix"]:
                continue  # A different boost can change the post-Q substitution.
            def bonus(double,triple):
                def points(code):
                    a = actual[code]
                    return a["actual_points"] + (a["protection"] if team["chip"] == "no_negative" else 0)
                return points(double) + (2 * points(triple) if triple else 0)
            for method,(double,triple) in selections.items():
                old_pick = team["boost"],team["triple"]
                ledger.append(dict(year=year,round=rnd,event=event["name"],timing=row["timing"],
                                   method=method,base=old_pick[0],base_triple=old_pick[1],boost=double,
                                   triple=triple,changed=old_pick != (double,triple),
                                   gain=bonus(double,triple)-bonus(*old_pick)))
    return pd.DataFrame(ledger)


if __name__ == "__main__":
    frame = simulate()
    frame.to_csv("outputs/phase7/matched.csv",index=False)
    print(frame.groupby(["year","method"]).agg(rounds=("gain","size"),changes=("changed","sum"),
                                                gain=("gain","sum")))
