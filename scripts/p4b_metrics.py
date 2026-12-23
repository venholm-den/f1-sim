"""Prediction and decision metrics for the Phase 4B replay, on untimed post-opening weekends."""
import argparse
from itertools import combinations
import json
from pathlib import Path
from statistics import mean

import pandas as pd

from scripts import dynamic_chips as d
from src.fantasy_chip_strategy import _market
from src.fantasy_team import pick_teams


def actuals(year):
    data, market, _ = d.read_market(Path.cwd(), year)
    return {n: {c: r["actual_points"] for c, r in d.outcomes(data, n, d.active(market[n])).items()}
            for n in market}


def pick(week, budget):
    ds, cs = _market(week["drivers"], week["constructors"])
    best, = pick_teams(ds, cs, budget=budget, top=1)
    return [a["code"] for a in best["drivers"] + best["constructors"]], best["boost"]


def metrics(projection, actual, budget):
    out = {}
    scored = {}
    for kind, top in (("drivers", 5), ("constructors", 2)):
        rows = [a for a in projection[kind] if actual.get(a["code"]) is not None]
        frame = pd.DataFrame(dict(p=[a["points"] for a in rows], y=[actual[a["code"]] for a in rows],
                                  price=[a["price"] for a in rows]))
        out[kind[:-1] + "_mae"] = (frame.p - frame.y).abs().mean()
        out[kind[:-1] + "_spearman"] = frame.p.corr(frame.y, method="spearman")
        out[kind[:-1] + "_topk"] = len(set(frame.nlargest(top, "p").index) & set(frame.nlargest(top, "y").index)) / top
        pairs = [(i, j) for i, j in combinations(range(len(frame)), 2)
                 if abs(frame.price[i] - frame.price[j]) <= 2 and frame.y[i] != frame.y[j]]
        out[kind[:-1] + "_pairs"] = mean(float((frame.p[i] - frame.p[j]) * (frame.y[i] - frame.y[j]) > 0)
                                         for i, j in pairs) if pairs else float("nan")
        scored[kind] = rows
    week = {k: [dict(a) for a in v] for k, v in scored.items()}
    team, boost = pick(week, budget)
    oracle_week = {k: [dict(a, points=actual[a["code"]]) for a in v] for k, v in scored.items()}
    best, best_boost = pick(oracle_week, budget)
    value = lambda codes, b: sum(actual[c] for c in codes) + actual[b]
    out["lineup_actual"] = value(team, boost)
    out["regret"] = value(best, best_boost) - out["lineup_actual"]
    return out


def run(replay, output):
    rows = json.loads(Path(replay).read_bytes())["decisions"]
    control = {(r["year"], r["round"]): r for r in rows if r["policy"] == "local_yield"}
    cache = {}
    records = []
    for r in rows:
        if r["round"] == 1 or r["timing"] == "timed" or "projection" not in r or r["policy"] == "combo_joint":
            continue
        year = r["year"]
        if year not in cache:
            cache[year] = actuals(year)
        budget = control[(year, r["round"])]["lineup"]["budget"]
        records.append(dict(policy=r["policy"], year=year, round=r["round"],
                            **metrics(r["projection"], cache[year][r["round"]], budget)))
    frame = pd.DataFrame(records)
    output.mkdir(parents=True, exist_ok=True)
    frame.to_csv(output / "prediction_by_round.csv", index=False)
    summary = frame.groupby("policy").mean(numeric_only=True).drop(columns=["year", "round"])
    summary["weekends"] = frame.groupby("policy").size()
    summary.to_csv(output / "prediction_summary.csv")
    print(summary.round(3).to_string())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("replay", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.replay, args.output)
