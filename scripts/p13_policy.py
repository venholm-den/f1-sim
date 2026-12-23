"""Offline Phase 13 comparison of banked transfers, chip deferral and partial evidence."""
import argparse
import csv
from collections import defaultdict
from functools import lru_cache
from math import isfinite
from pathlib import Path
from statistics import median
from unittest.mock import patch

import numpy as np

from scripts import phase9, p12_fantasy, p13_chip_paths, p12_report

ORIGINAL = phase9.season
EXTRA = Path("outputs/phase13/coverage/drivers.csv")
ARMS = ("recent", "driver_half", "driver_full", "bank", "bank_guard", "defer", "integrated")
POLICIES = dict.fromkeys(ARMS, ("recent", ""))


@lru_cache(maxsize=1)
def read_extra():
    values = defaultdict(dict)
    with EXTRA.open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            key = int(row["year"]), int(row["round"])
            code, points = row["code"], float(row["points"])
            if not isfinite(points) or code in values[key]:
                raise ValueError("Invalid supplemental forecast")
            values[key][code] = points
    if len(values) != 2 or any(len(v) != 22 for v in values.values()):
        raise ValueError("Unexpected coverage")
    return dict(values)


def supplement(week, extra, weight):
    if not extra or weight == 0:
        return week
    if {a["code"] for a in week["drivers"]} != extra.keys():
        raise ValueError("Incomplete driver set")
    return dict(week, drivers=[dict(a, points=(1-weight)*a["points"] + weight*extra[a["code"]])
                              for a in week["drivers"]])


def defer(gain, history, left, remaining):
    return (left > remaining and len(history) >= 3
            and gain + 10 < np.quantile(history, 1 - remaining / left))


def alternative(team, state, week):
    """Undo one affordable same-market swap to preserve an extra free transfer."""
    if team["transfers"] != state["free_transfers"] or not team["transfers"]:
        return None
    assets = {a["code"]: a for a in week["drivers"] + week["constructors"]}
    drivers = {a["code"] for a in week["drivers"]}
    points = {code: a["points"] for code, a in assets.items()}
    owned = set(state["current"])
    selected = set(team["drivers"] + team["constructors"])
    if not owned <= assets.keys():
        return None
    best = None
    for remove in sorted(selected - owned):
        for keep in sorted(owned - selected):
            if (remove in drivers) != (keep in drivers):
                continue
            roster = sorted(selected - {remove} | {keep})
            cost = round(sum(assets[c]["price"] for c in roster), 6)
            if cost > team["budget"]:
                continue
            ds = sorted(drivers.intersection(roster))
            boost = max(ds, key=points.get)
            score = sum(points[c] for c in roster) + points[boost]
            loss = points[remove] + points[team["boost"]] - points[keep] - points[boost]
            if best is None or loss < best[0]:
                best = loss, dict(team, drivers=ds, constructors=sorted(set(roster)-drivers), boost=boost,
                                  cost=cost, next_bank=round(team["budget"]-cost, 6), next_free=3,
                                  transfers=len(set(roster)-owned), transfers_in=sorted(set(roster)-owned),
                                  transfers_out=sorted(owned-set(roster)), expected_net=score, penalty=0)
    return best


def season(year, common=False, *, policies, adjust):
    original_replay = phase9.engine.replay
    current = {}
    losses = defaultdict(list)
    gains = defaultdict(list)

    def overlay(policy, y, rnd, week, prior):
        weight = {"driver_half": .5, "driver_full": 1., "integrated": .5}.get(policy, 0.)
        current[policy] = supplement(week, read_extra().get((y, rnd)), weight)
        return current[policy]

    def replay(season_year, *, chooser, **kwargs):
        def choose(name, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner):
            report, row = chooser(name, state, boost, quote, prior, events, rnd, last, models,
                                  reference, rules, planner=planner)
            policy = name.split("__", 1)[1]
            plan = row["plan"]
            chip = plan["chips"][0]
            now = plan["gains"][0]
            left = state["rounds_left"]
            if (policy in ("defer", "integrated") and chip and chip != "final_fix"
                    and not row["reserve"] and set(state["current"]) <= {a["code"] for a in quote}
                    and defer(now[chip], gains[name, chip], left, 6-len(state["used"]))):
                row = p13_chip_paths.force(report, row, None)
            for kind, gain in now.items():
                gains[name, kind].append(gain)
            if (policy in ("bank", "bank_guard", "integrated") and not chip and not row["reserve"]
                    and state["current"] and left > 1 and plan["chips"][1] not in ("wildcard", "limitless")):
                candidate = alternative(row["lineup"], state, current[policy])
                if candidate:
                    loss, team = candidate
                    history = losses[name]
                    threshold = min(10., median(history)) if history else 0.
                    if policy == "bank_guard":
                        threshold = 0.
                    if loss < threshold:
                        report["baseline"] = team
                        row.update(lineup=team, source=policy, rolling_steps=[])
                    history.append(max(0., loss))
            return report, row
        return original_replay(season_year, chooser=choose, **kwargs)

    with patch.object(phase9.engine, "replay", replay):
        return ORIGINAL(year, common, policies=policies, adjust=overlay)


def run(folder):
    pins = {p: phase9.engine.u.digest(p) for p in (Path(__file__), Path(phase9.__file__),
            Path(p13_chip_paths.__file__), EXTRA)}
    with patch.object(phase9, "season", season):
        phase9.run(folder, policies=POLICIES, extra_pins=pins)
    p12_fantasy.audit(folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    run(parser.parse_args().folder)
