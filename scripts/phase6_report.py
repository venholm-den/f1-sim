"""Verify the replay and evaluate forecast and boost decisions independently."""
import argparse
import json
from pathlib import Path

import pandas as pd

from scripts import p6_gap, p6_panels, p6_paths, phase5_report, phase6


def pick(form, ridge, drivers, sprint, tilt):
    def rank(code):
        f, r = form[code], ridge[code]
        m = (f["points"] + r["points"]) / 2
        gap = abs(f["points"] - r["points"])
        w = (.25 if sprint else .15) if tilt and gap <= max(m, 1) else 0.
        return m + w * min(gap, .5 * max(m, 0)), f["price"], m, code
    return max(drivers, key=rank)


def diagnostics(folder):
    replay = json.loads((folder / "replay.json").read_bytes())
    rows = {(r["year"], r["round"], r["policy"]): r for r in replay["decisions"]}
    accuracy, boosts = [], []
    for year in (2024, 2025, 2026):
        raw, market, _ = phase6.engine.d.read_market(Path.cwd(), year)
        for event in raw["races"]:
            rnd = int(event["roundNumber"])
            field = phase6.engine.d.active(market[rnd])
            actual = phase6.engine.d.outcomes(raw, rnd, field)
            choices = {p: rows[year, rnd, p] for p in replay["arms"]}
            if rnd == 1 or choices["local_yield"]["timing"] == "timed":
                continue
            for policy, row in choices.items():
                if policy.endswith(("_growth", "_flex")):
                    continue
                for kind in ("drivers", "constructors"):
                    forecast = pd.Series({a["code"]: a["points"] for a in row["projection"][kind]})
                    truth = pd.Series({c: actual[c]["actual_points"] for c in forecast.index})
                    if truth.isna().any() or forecast.isna().any():
                        raise ValueError("Missing settlement or prediction")
                    accuracy.append(dict(year=year, round=rnd, policy=policy, market=kind,
                                         mae=(forecast - truth).abs().mean(),
                                         rho=forecast.rank().corr(truth.rank())))
            form, ridge = [{a["code"]: a for a in choices[p]["projection"]["drivers"]}
                           for p in phase6.CONTROLS]
            for policy in ("equal_mean", "ridge_rank"):
                row = choices[policy]
                if row["chip"] in ("autopilot", "final_fix") or row["fix"]:
                    continue
                team = row["lineup"]
                drivers = [c for c in team["drivers"] if c != team["triple"]]
                scores = {c: actual[c]["actual_points"] + (
                    actual[c]["protection"] if row["chip"] == "no_negative" else 0) for c in drivers}
                base, alt = [pick(form, ridge, drivers, event["sprint"], flag) for flag in (False, True)]
                boosts.append(dict(year=year, round=rnd, policy=policy, mean_pick=base, tilt_pick=alt,
                                   delta=scores[alt]-scores[base], vs_played=scores[alt]-scores[team["boost"]],
                                   regret=max(scores.values())-scores[alt]))
    events = raw["seasonResult"]["raceResults"]
    pace_gap = [p6_gap.diagnose(rows[2026, n, "ridge_rank_pace"], events[str(n)])
                for n in range(1, len(events) + 1)]
    pd.DataFrame(pace_gap).to_csv(folder / "pace_gap.csv", index=False)
    acc = pd.DataFrame(accuracy)
    boost = pd.DataFrame(boosts)
    acc.to_csv(folder / "accuracy.csv", index=False)
    boost.to_csv(folder / "boost.csv", index=False)
    print(acc.groupby(["year","policy","market"])[["mae","rho"]].mean().round(3))
    print(boost.assign(changed=boost.mean_pick != boost.tilt_pick).groupby(
        ["year","policy"])[["changed","delta","vs_played","regret"]].sum())


def report(folder):
    scores, frame = phase5_report.check(folder)
    if set(scores.index) != set(phase6.policies()):
        raise ValueError("Incomplete Phase 6 screen")
    base = frame[frame.policy == "local_yield"].set_index(["year", "round"])
    frame = frame.join(base[["chip", "net"]], on=["year", "round"], rsuffix="_control")
    frame["gain"] = frame.net - frame.net_control
    frame.to_csv(folder / "verified.csv", index=False, encoding="utf-8-sig")
    p6_paths.paired(frame).to_csv(folder / "paired.csv", index=False)
    content = dict(scores=scores.reset_index().to_dict("records"), rows=frame.to_dict("records"))
    page = phase5_report.PAGE.replace("Phase 5", "Phase 6").replace("PHASE 5", "PHASE 6")
    page = page.replace("const names={", "const names={equal_mean:'Equal mean',").replace(
        "_joint:", "_pace:' + pace',_growth:' + growth',_pace_growth:' + pace and growth',_flex:' + flexibility',_joint:")
    page = page.replace("Final Fix uses qualifying classification as a grid proxy.",
                        "Growth and flexibility affect selection utility only. Forecast errors exclude these adjustments.")
    page = page.replace("<th>Team</th>", "<th>Budget ($M)</th><th>Team</th>").replace(
        "r.chip_control,r.team", "r.chip_control,r.budget.toFixed(1),r.team")
    diagnostics(folder)
    page = page.replace("<script>", p6_panels.panels(folder) + "<script>")
    html = page.replace("DATA", json.dumps(content, allow_nan=False).replace("<", r"\u003c"))
    (folder / "dashboard.html").write_text(html, encoding="utf8")
    print(len(frame), "verified decisions")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    report(parser.parse_args().folder)
