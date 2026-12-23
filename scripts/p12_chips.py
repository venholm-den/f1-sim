"""Exploratory continuous replay after the reset diagnostic exposed chip interactions."""
import argparse
from pathlib import Path
from unittest.mock import patch

from scripts import p12_fantasy, phase9
from src.fantasy_chip_calendar import schedule

ORIGINAL = phase9.season
POLICIES = dict.fromkeys(("recent", "timed_discount", "timed_priority", "timed_shrink"), ("recent", ""))
CHIP = "triple_boost"


def reconsider(plan, used, policy, timed_count, elapsed):
    if (policy == "recent" or plan["chips"][0] or CHIP in used
            or CHIP not in plan["gains"][0] or CHIP not in plan["chips"]):
        return None
    now, *future = [dict(g) for g in plan["gains"]]
    for offset, gains in enumerate(future, 1):
        if CHIP not in gains:
            continue
        if policy == "timed_discount":
            gains[CHIP] *= .95 ** offset
        elif policy == "timed_priority":
            gains[CHIP] *= (timed_count + 1) / (elapsed + 2)
        elif policy == "timed_shrink":
            gains[CHIP] = (gains[CHIP] + now[CHIP]) / 2
        else:
            raise ValueError("Unknown chip policy")
    path = schedule([now, *future], used)
    if path["chips"][0] == CHIP:
        return dict(path, gains=[now, *future], recommended=CHIP, post_q_hurdle=None)
    return None


def season(year, common=False, *, policies, adjust):
    original_replay = phase9.engine.replay

    def replay(season_year, *, chooser, **kwargs):
        observed = set()

        def choose(name, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner):
            report, row = chooser(name, state, boost, quote, prior, events, rnd, last,
                                  models, reference, rules, planner=planner)
            if models is None or row["reserve"] or not set(state["current"]) <= {a["code"] for a in quote}:
                return report, row
            observed.add(rnd)
            policy = name.split("__", 1)[1]
            plan = reconsider(row["plan"], state["used"], policy, len(observed - {rnd}), rnd - 1)
            if plan:
                team = next(a["lineup"] for a in report["alternatives"] if a["chip"] == CHIP and a["available"])
                row.update(plan=plan, lineup=team, source=policy, rolling_steps=[])
            return report, row

        return original_replay(season_year, chooser=choose, **kwargs)

    with patch.object(phase9.engine, "replay", replay):
        return ORIGINAL(year, common, policies=policies, adjust=adjust)


def run(folder):
    pins = {p: phase9.engine.u.digest(p) for p in (Path(__file__), Path(phase9.__file__), Path(p12_fantasy.__file__))}
    with patch.object(phase9, "season", season):
        phase9.run(folder, policies=POLICIES, extra_pins=pins)
    p12_fantasy.audit(folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    run(parser.parse_args().folder)
