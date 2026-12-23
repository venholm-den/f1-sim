"""Offline Phase 7 path audit and paired diagnostics."""
import argparse
import json
from pathlib import Path

import pandas as pd

from scripts import p7_stress, phase5_report, phase7


def compare(frame):
    rows = []
    for (policy, year), group in frame.groupby(["policy", "year"]):
        if policy in phase7.CONTROLS:
            continue
        parent = "pace_adaptive" if policy.startswith("adaptive_") else phase7.PACE
        other = frame[(frame.policy == parent) & (frame.year == year)]
        paired = group.merge(other, on="round", suffixes=("", "_ref"), validate="one_to_one")
        if len(paired) != len(group):
            raise ValueError("Unpaired rounds")
        delta = paired.net - paired.net_ref
        best = delta.idxmax()
        rosters = paired.team.str.split().map(frozenset) != paired.team_ref.str.split().map(frozenset)
        boost = (paired.boost != paired.boost_ref) | (paired.triple != paired.triple_ref)
        rows.append(dict(policy=policy,year=year,reference=parent,net=delta.sum(),
                         changed_squads=rosters.sum(),changed_boosts=boost.sum(),
                         wins=(delta>0).sum(),losses=(delta<0).sum(),
                         best_event=paired.loc[best,"event"] if delta.max()>0 else "",
                         best_gain=max(0,delta.max()),without_best=delta.sum()-max(0,delta.max()),
                         timed=delta[paired.timing=="timed"].sum(),
                         other=delta[paired.timing!="timed"].sum(),
                         budget_delta=round(paired.budget.iloc[-1]-paired.budget_ref.iloc[-1],2)))
    return pd.DataFrame(rows)


def table(data):
    return '<div class=scroll>' + data.to_html(index=False,border=0,justify="right") + '</div>'


def report(folder):
    scores, frame = phase5_report.check(folder)
    replay = json.loads((folder / "replay.json").read_bytes())
    if set(scores.index) != set(phase7.policies()) or len(frame) != 71 * len(scores):
        raise ValueError("Incomplete Phase 7 replay")
    coverage = pd.read_csv(folder.parent / "coverage.csv")
    if len(coverage) != 71 or coverage.duplicated(["year","round"]).any():
        raise ValueError("Coverage drift")
    paired = compare(frame)
    paired.to_csv(folder / "paired.csv", index=False)
    stress = p7_stress.stress(replay)
    stress.to_csv(folder / "stress.csv", index=False)
    base = frame[frame.policy == "local_yield"].set_index(["year","round"])
    frame = frame.join(base[["chip","net"]], on=["year","round"], rsuffix="_control")
    frame["gain"] = frame.net - frame.net_control
    frame.to_csv(folder / "verified.csv", index=False, encoding="utf-8-sig")
    matched = pd.read_csv(folder.parent / "matched.csv")
    matched = matched.groupby(["year","method"],as_index=False).agg(
        rounds=("gain","size"),changes=("changed","sum"),gain=("gain","sum"))
    counts = coverage.groupby(["year","timing"]).size().unstack(fill_value=0).reset_index()
    labels = {"local_yield":"Value draft", "local_yield_flex":"Value draft + flexibility",
              "ridge_rank_pace":"Ridge + pace", "pace_fixed":"Pace + fixed reserve",
              "pace_adaptive":"Pace + adaptive reserve", "pace_local":"Pace + Gemma penalty"}
    for arm in ("median","claude","qwen"):
        name = {"median":"median","claude":"Claude","qwen":"Qwen"}[arm]
        labels["pace_"+arm] = "Pace + "+name+" boost"
        labels["adaptive_"+arm] = "Adaptive + "+name+" boost"
    summary = paired[paired.year == 2026].sort_values("net", ascending=False).copy()
    for key in ("policy","reference"):
        summary[key] = summary[key].map(labels)
    fails = stress[stress.first_shortfall > 0]
    panels = f"""
<h2>2026 · What survives removing the biggest gain?</h2>
<p>Each variant is compared with its own starting strategy. Later decisions stay fixed.
Timed rounds can inherit roster changes from earlier weekends.</p>
{table(summary[["policy","reference","net","timed","other","best_event","best_gain","without_best"]])}
<h2>Boost rules on identical Ridge + pace squads</h2>
<p>Only the multipliers change. Openers, Autopilot and Final Fix rounds are excluded.
Each round starts with the recorded holdings and previous boost.</p>
{table(matched)}
<h2>Historical coverage and budgets</h2>
{table(counts)}
<p>{len(fails)} of {len(stress)} fixed purchase paths encountered a shortfall under alternative inactive sale prices.
These checks hold every decision fixed and stop at the first funding gap.</p>
{table(fails) if len(fails) else ""}
"""
    page = phase5_report.PAGE.replace("Phase 5","Phase 7").replace("PHASE 5","PHASE 7")
    page = page[:page.index("const names=")] + "const names=" + json.dumps(labels) + (
        ";function label(k){return names[k]}\n") + page[page.index("const leader="):]
    page = page.replace("Final Fix uses qualifying classification as a grid proxy.", "")
    page = page.replace("signed(leader[2026]-6000)",
        "signed(leader[2026]-5973)+' vs 5,973  /  '+signed(leader[2026]-6000)")
    page = page.replace("<th>Team</th>", "<th>2×</th><th>3×</th><th>Team</th>").replace(
        "r.chip_control,r.team", "r.chip_control,r.boost,r.triple,r.team")
    if (folder / "replanned.csv").exists():
        rerun = pd.read_csv(folder / "replanned.csv")
        rerun[["sale_basis","strategy"]] = rerun.policy.str.split("_",n=1,expand=True)
        totals = rerun.pivot_table(index="sale_basis",columns="strategy",values="net",aggfunc="sum")
        if len(rerun) != 138 or any(totals.loc["original", key] != scores.loc[key, "2026"]
                                    for key in ("pace_fixed","ridge_rank_pace")):
            raise ValueError("Repricing control drift")
        totals["gain"] = totals.pace_fixed - totals.ridge_rank_pace
        caveat = (f"<p><strong>Price sensitivity</strong> · Fixed reserve scored "
                  f"{totals.loc['original','pace_fixed']:,} under the original convention, "
                  f"{totals.loc['archive','pace_fixed']:,} with archived sale prices and "
                  f"{totals.loc['continuity','pace_fixed']:,} with continuous prices. "
                  "Only six 2026 weekends used timed hybrid forecasts.</p>")
        page = page.replace("<section>", caveat + "<section>", 1)
        panels += "<h2>2026 · Replanning with different sale prices</h2>"
        panels += "<p>Original uses the last active price, archive uses the inactive listing and continuity applies the last recorded change.</p>"
        panels += table(totals.reset_index())
    page = page.replace("<script>",panels + "<script>")
    content = dict(scores=scores.reset_index().to_dict("records"),rows=frame.to_dict("records"))
    page = page.replace("DATA", json.dumps(content, allow_nan=False).replace("<",r"\u003c"))
    (folder / "dashboard.html").write_text(page,encoding="utf8")
    print(len(frame),"verified decisions,",len(fails),"funding gaps")
    print(summary.to_string(index=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    report(parser.parse_args().folder)
