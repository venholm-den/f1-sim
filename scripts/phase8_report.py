"""Validate complete Phase 8 trajectories independently from the optimizer."""
import argparse
import json
from pathlib import Path

import pandas as pd

from scripts import phase8 as p, p4_price_audit, p8_check, p8_prices


def available():
    roots = {"main":Path.cwd(),"desktop":Path.home()/"AppData/Local/RaceWorkbench",
             "recovery":Path.home()/"OneDrive/Documents/GitHub/f1-sim"}
    archive = p8_prices.captures(roots)
    raw, market, _ = p.engine.d.read_market(Path.cwd(),2026)
    gaps = []
    for n,event in enumerate(raw["races"],1):
        _, records = p8_prices.quotes(archive[2026,n],event)
        if not records:
            continue
        current = {r["code"]:float(r["price"]) for t,_,_,r in records
                   if t == records[-1][0] and r["is_active"].lower()=="true"}
        retrospective = {r["code"]:r["price"] for r in p.engine.d.active(market[n])
                         if r["asset_type"] == "driver"}
        gaps.append(dict(round=n, captured=records[-1][0].isoformat(), drivers=len(current),
                         retrospective_only=" ".join(sorted(retrospective.keys()-current.keys())),
                         official_only=" ".join(sorted(current.keys()-retrospective.keys())),
                         different_price=" ".join(sorted(c for c in current.keys() & retrospective.keys()
                                                        if current[c] != retrospective[c]))))
    if [(r["round"],r["retrospective_only"],r["official_only"]) for r in gaps
        if r["retrospective_only"] or r["official_only"]] != [(19,"HIR","OCO")]:
        raise ValueError("Re-evaluate roster intersection")
    return pd.DataFrame(gaps)


def verify(rows, common=False):
    years = (2026,) if common else (2024,2025,2026)
    _, pins = p.engine.u.archive(p.eb55.ADAPTIVE)
    ledger = []
    for year in years:
        raw, _, pin = p.engine.d.read_market(Path.cwd(),year)
        if pins[str(year)] != pin:
            raise ValueError("Market drift")
        for mode in p.MODES:
            for arm in p.ARMS:
                path = [r for r in rows if r["year"]==year and r["policy"]==mode+"__"+arm]
                p8_check.validate(path, raw)
                audit = p4_price_audit.check_path(path,raw,mode)
                for row, score in zip(path,audit,strict=True):
                    team = row["lineup"]
                    if not 0 <= row["reserve"] <= row["end"]["bank"]:
                        raise ValueError("Invalid cash reserve")
                    if common and row["round"] == 19 and ("HIR" in team["drivers"] or
                                                         (row["fix"] or {}).get("incoming")=="HIR"):
                        raise ValueError("Unavailable driver")
                    score.update(arm=arm,scenario=mode,common=common,event=row["event"],timing=row["timing"],
                                 selected=row["selected"],reserve=row["reserve"],boost=team["boost"],
                                 triple=team["triple"] or "",chip=row["chip"] or "",
                                 team=" ".join(team["drivers"]+team["constructors"]))
                    ledger.append(score)
    if len(ledger) != len(rows):
        raise ValueError("Unrecognized path")
    return pd.DataFrame(ledger)


def summarize(frame):
    totals = frame.groupby(["arm","year","scenario"]).net.sum().unstack(["year","scenario"])
    annual = pd.DataFrame(index=totals.index)
    for year in (2024,2025,2026):
        annual[str(year)] = totals[year].min(axis=1)
    for mode in p.MODES:
        annual[mode] = totals[2026,mode]
    annual["min_total"] = sum(totals[y] for y in (2024,2025,2026)).min(axis=1)
    annual["passes"] = annual["2026"] > 6000
    old = totals[[c for c in totals if c[0] < 2026]]
    annual["prior_ok"] = (old >= old.loc["local_yield"]).all(axis=1)
    return annual.sort_values(["2026","min_total"],ascending=False)


def report(folder):
    data = json.loads((folder/"replay.json").read_bytes())
    if data["activated"] or any(p.engine.u.digest(Path(k)) != v for k,v in data["hashes"].items()):
        raise ValueError("Phase 8 input drift")
    available().to_csv(folder/"availability.csv",index=False)
    normal = verify(data["decisions"])
    baseline = pd.read_csv(p.BASE.parent/"replanned.csv")
    for mode in p.MODES:
        expected = baseline.loc[baseline.policy == mode+"_pace_fixed","net"].tolist()
        path = normal[(normal.scenario == mode) & (normal.year == 2026) & (normal.arm == p.PACE)]
        if path.net.tolist() != expected:
            raise ValueError("Phase 7 price sensitivity control drift")
    restricted = verify(json.loads((folder/"common.json").read_bytes()),True)
    frame = pd.concat([normal,restricted],ignore_index=True)
    frame.to_csv(folder/"verified.csv",index=False)
    scores = summarize(normal)
    common = restricted.groupby(["arm","scenario"]).net.sum().unstack()
    scores["common_min"] = common.min(axis=1)
    scores["both_pass"] = scores.passes & (scores.common_min > 6000)
    scores.to_csv(folder/"leaderboard.csv")
    common.to_csv(folder/"common.csv")
    print(len(frame),"verified decisions")
    print(scores.to_string())
    content = dict(scores=scores.reset_index().to_dict("records"),rows=frame.to_dict("records"))
    html = Path(__file__).with_name("phase8.html").read_text(encoding="utf8")
    (folder/"dashboard.html").write_text(html.replace("__PAYLOAD__",json.dumps(content,allow_nan=False)
                                         .replace("<",r"\u003c")),encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    report(parser.parse_args().folder)
