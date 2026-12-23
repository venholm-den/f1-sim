"""Validate complete Phase 9 trajectories independently from the optimizer."""
import argparse
import json
from pathlib import Path

import pandas as pd

from scripts import phase9 as p, p4_price_audit, p8_check
from scripts.phase8_report import available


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
        raise ValueError("Phase 9 input drift")
    available().to_csv(folder/"availability.csv",index=False)
    normal = verify(data["decisions"])
    restricted = verify(json.loads((folder/"common.json").read_bytes()),True)
    frame = pd.concat([normal,restricted],ignore_index=True)
    frame.to_csv(folder/"verified.csv",index=False)
    scores = summarize(normal)
    common = restricted.groupby(["arm","scenario"]).net.sum().unstack()
    scores["common_min"] = common.min(axis=1)
    scores["both_pass"] = scores.passes & (scores.common_min > 6000)
    old = normal[normal.year < 2026].groupby(["arm","year","scenario"]).net.sum().unstack(["year","scenario"])
    scores["flex_ok"] = (old >= old.loc[p.VALUE]).all(axis=1)
    scores["pass_all"] = scores.both_pass & scores.prior_ok
    scores["worst"] = scores[["2026","common_min"]].min(axis=1)
    scores = scores.sort_values(["pass_all","worst","min_total"],ascending=False,kind="stable")
    comparisons = []
    for key, (source, planner) in p.ARMS.items():
        if not planner:
            continue
        for (year, mode, shared), part in frame.groupby(["year","scenario","common"]):
            a = part[part.arm == key].set_index("round")
            b = part[part.arm == source].set_index("round")
            gain = a.net - b.net
            comparisons.append(dict(policy=key, reference=source, year=year, scenario=mode, common=shared,
                                    changes=int((a.chip != b.chip).sum()),gain=int(gain.sum()),
                                    excluding_best=int(gain.sum()-max(0,gain.max()))))
    effects = pd.DataFrame(comparisons)
    effects.to_csv(folder/"chips.csv",index=False)
    scores.to_csv(folder/"leaderboard.csv")
    common.to_csv(folder/"common.csv")
    print(len(frame),"verified decisions")
    print(scores.to_string())
    content = dict(chips=effects.to_dict("records"),scores=scores.reset_index().to_dict("records"),rows=frame.to_dict("records"))
    html = Path(__file__).with_name("phase9.html").read_text(encoding="utf8")
    (folder/"dashboard.html").write_text(html.replace("__PAYLOAD__",json.dumps(content,allow_nan=False)
                                         .replace("<",r"\u003c")),encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    report(parser.parse_args().folder)
