"""Exploratory sensitivity to short-lived constructor changes and transfer thresholds."""
import argparse
from pathlib import Path
from unittest.mock import patch

from scripts import p13_policy as p, phase9, p12_fantasy

ARMS = ("recent", "constructor", "constructor_half", "constructor_late", "constructor_flip",
        "constructor_pair", "timed_stability", "protected")
POLICIES = dict.fromkeys(ARMS, ("recent", ""))


def retain(team, state, week, threshold, paired=False, recent_buys=None):
    """Keep an owned constructor if switching is worth less than the opportunity cost."""
    points = {a["code"]: a["points"] for a in week["constructors"]}
    prices = {a["code"]: a["price"] for a in week["constructors"]}
    incoming = set(team["transfers_in"]) & points.keys()
    outgoing = set(team["transfers_out"]) & points.keys()
    if paired and team["transfers"] < state["free_transfers"]:
        return None
    best = None
    for old in sorted(outgoing):
        if recent_buys is not None and old not in recent_buys:
            continue
        for new in sorted(incoming):
            count = team["transfers"] - 1
            fee = -10 * max(0, count - state["free_transfers"])
            loss = points[new] - points[old] + team["penalty"] - fee
            cost = round(team["cost"] + prices[old] - prices[new], 6)
            if cost > team["budget"] or loss >= threshold or (best and loss >= best[0]):
                continue
            held = dict(team, constructors=sorted(set(team["constructors"]) - {new} | {old}),
                        transfers=count, transfers_in=sorted(set(team["transfers_in"]) - {new}),
                        transfers_out=sorted(set(team["transfers_out"]) - {old}),
                        next_free=2 + int(count < state["free_transfers"]), cost=cost, penalty=fee,
                        next_bank=round(team["budget"] - cost, 6),
                        expected_net=round(team["expected_net"] - loss, 6))
            best = loss, held
    return best[1] if best else None


def season(year, common=False, *, policies, adjust):
    original = phase9.engine.replay
    projections, purchases = {}, {}

    def overlay(policy, y, rnd, week, prior):
        if policy != "recent":
            week = p.supplement(week, p.read_extra().get((y, rnd)), .5)
        projections[policy] = week
        return week

    def replay(season_year, *, chooser, **kwargs):
        def choose(name, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner):
            report, row = chooser(name, state, boost, quote, prior, events, rnd, last,
                                  models, reference, rules, planner=planner)
            policy = name.split("__")[1]
            week = projections[policy]
            team = row["lineup"]
            left = state["rounds_left"]
            if (policy != "recent" and not row["plan"]["chips"][0] and not row["reserve"]
                    and left > 1 and team["transfers"] and set(state["current"]) <=
                    {a["code"] for k in ("drivers", "constructors") for a in week[k]}):
                replacement = None
                late = state["played"] >= left
                if policy != "timed_stability" and (policy not in ("constructor_late", "protected") or late):
                    replacement = retain(team, state, week, 5 if policy == "constructor_half" else 10,
                                         paired=policy == "constructor_pair",
                                         recent_buys=purchases.get(name, []) if policy == "constructor_flip" else None)
                if not replacement and models and policy in ("timed_stability", "protected"):
                    candidate = p.alternative(team, state, week)
                    if candidate and candidate[0] < 5:
                        replacement = candidate[1]
                if replacement:
                    report["baseline"] = replacement
                    row.update(lineup=replacement, source=policy, rolling_steps=[])
            purchases[name] = [] if row["lineup"]["restores"] else row["lineup"]["transfers_in"]
            return report, row
        return original(season_year, chooser=choose, **kwargs)

    with patch.object(phase9.engine, "replay", replay):
        return p.ORIGINAL(year, common, policies=policies, adjust=overlay)


def run(folder):
    pins = {path: phase9.engine.u.digest(path) for path in
            (Path(__file__), Path(p.__file__), Path(phase9.__file__), p.EXTRA)}
    with patch.object(phase9, "season", season):
        phase9.run(folder, policies=POLICIES, extra_pins=pins)
    p12_fantasy.audit(folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    run(parser.parse_args().folder)
