"""Replan ordinary fallback rounds until the next scheduled chip, up to three races."""
import argparse
from pathlib import Path
from statistics import median
from unittest.mock import patch

from scripts import p12_fantasy as experiment, phase9
from scripts.p6_forecast import _history
from src import fantasy_rolling

ORIGINAL = phase9.season
POLICIES = dict.fromkeys(("recent", "rolling_flat", "rolling_price", "rolling_calibrated"), ("recent", ""))


def project(week, events, history, chips, drift):
    """Anchor next weeks on current form. Only use future weekend names and sprint flags."""
    rnd = week["round"]
    weeks = [week]
    for horizon, chip in enumerate(chips[1:3], 1):
        if chip:
            break
        event = events[rnd + horizon]
        scale = (1.25 if event["sprint"] else 1.) / (1.25 if events[rnd]["sprint"] else 1.)
        future = dict(round=rnd + horizon, event=event["name"])
        for kind in ("drivers", "constructors"):
            future[kind] = []
            for asset in week[kind]:
                code = asset["code"]
                moves = [h[code]["price_change"] for h in history[-5:]
                         if code in h and h[code]["price_change"] is not None]
                move = median(moves) if drift and len(moves) >= 3 else 0.
                price = max(.1, round(asset["price"] + horizon * move, 1))
                future[kind].append(dict(asset, price=price, points=asset["points"] * scale))
        weeks.append(future)
    return weeks


def season(year, common=False, *, policies, adjust):
    original_replay = phase9.engine.replay

    def replay(season_year, *, chooser, **kwargs):
        cache = {}

        def choose(name, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner):
            report, row = chooser(name, state, boost, quote, prior, events, rnd, last, models,
                                  reference, rules, planner=planner)
            policy = name.split("__", 1)[1]
            chips = row["plan"]["chips"]
            if (policy == "recent" or models is not None or not state["current"] or row["reserve"]
                    or len(chips) < 2 or any(chips[:2])
                    or not set(state["current"]) <= {a["code"] for a in quote}):
                return report, row
            key = (policy, rnd, tuple(state["current"]), state["bank"], state["free_transfers"], tuple(chips))
            if key not in cache:
                week = row["projection"]
                history = _history(dict(week, season=year), prior)
                if policy == "rolling_calibrated":
                    week = experiment.adjust("calibrated", year, rnd, week, prior)
                weeks = project(week, events, history, chips, policy != "rolling_flat")
                cache[key] = fantasy_rolling.plan_rolling(
                    weeks, state["current"], state["bank"], state["free_transfers"],
                    rules=rules, triple_available=False, rounds_left=state["rounds_left"])["steps"]
            steps = cache[key]
            step = steps[0]
            team = report["baseline"]
            new = dict(team, boost=step["boost"], transfers_in=step["transfers_in"],
                       transfers_out=step["transfers_out"], transfers=len(step["transfers_in"]),
                       penalty=step["transfer_penalty"], next_bank=step["bank"], next_free=step["next_free"],
                       cost=round(team["budget"] - step["bank"], 6), expected_net=step["expected_points"])
            for kind in ("drivers", "constructors"):
                new[kind] = [a["code"] for a in row["projection"][kind] if a["code"] in step["assets"]]
            report["baseline"] = new
            row.update(lineup=new, rolling_steps=steps, source=policy)
            return report, row

        return original_replay(season_year, chooser=choose, **kwargs)

    with patch.object(phase9.engine, "replay", replay):
        return ORIGINAL(year, common, policies=policies, adjust=adjust)


def run(folder):
    pins = {Path(m.__file__): phase9.engine.u.digest(Path(m.__file__))
            for m in (phase9, experiment, fantasy_rolling)}
    pins[Path(__file__)] = phase9.engine.u.digest(Path(__file__))
    pins[experiment.SHIFTS] = experiment.PIN
    with patch.object(phase9, "season", season):
        phase9.run(folder, policies=POLICIES, extra_pins=pins)
    experiment.audit(folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    run(parser.parse_args().folder)
