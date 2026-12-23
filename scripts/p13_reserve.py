"""Apply the five-point constructor hurdle using only spendable funds, then test boost persistence."""
import json
from pathlib import Path
from unittest.mock import patch

from scripts import phase9, p13_policy, p13_retention, p13_boost, p12_fantasy

ORIGINAL = phase9.season
BASE = Path("outputs/phase13")
POLICIES = dict.fromkeys(("recent", "spendable"), ("recent", ""))
OVERLAYS = {"recent": ("recent", 0), "persistent": ("spendable", 10),
            "persistent_5": ("spendable", 5), "persistent_8": ("spendable", 8),
            "persistent_12": ("spendable", 12)}


def keep(team, state, week, reserve):
    if not 0 <= reserve <= team["next_bank"]:
        raise ValueError("Invalid reserve")
    available = dict(team, budget=round(team["budget"] - reserve, 6))
    replacement = p13_retention.retain(available, state, week, 5)
    if replacement:
        replacement["budget"] = team["budget"]
        replacement["next_bank"] = round(replacement["next_bank"] + reserve, 6)
    return replacement


def season(year, common=False, *, policies, adjust):
    engine_replay = phase9.engine.replay
    current = {}

    def overlay(policy, y, rnd, week, prior):
        if policy == "spendable":
            week = p13_policy.supplement(week, p13_policy.read_extra().get((y, rnd)), .5)
        current[policy] = week
        return week

    def replay(season_year, *, chooser, **kwargs):
        def choose(name, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner):
            report, row = chooser(name, state, boost, quote, prior, events, rnd, last,
                                  models, reference, rules, planner=planner)
            if (name.endswith("__spendable") and not row["plan"]["chips"][0]
                    and state["rounds_left"] > 1 and row["lineup"]["transfers"]):
                week = current["spendable"]
                if set(state["current"]) <= {a["code"] for k in ("drivers","constructors") for a in week[k]}:
                    replacement = keep(row["lineup"], state, week, row["reserve"])
                    if replacement:
                        report["baseline"] = replacement
                        row.update(lineup=replacement, source="spendable", rolling_steps=[])
            return report, row
        return engine_replay(season_year, chooser=choose, **kwargs)

    with patch.object(phase9.engine, "replay", replay):
        return ORIGINAL(year, common, policies=policies, adjust=overlay)


def run():
    pins = {path: phase9.engine.u.digest(path) for path in
            (Path(__file__), Path(phase9.__file__), Path(p13_policy.__file__), Path(p13_retention.__file__),
             Path(p13_boost.__file__), p13_policy.EXTRA)}
    with patch.object(phase9, "season", season):
        phase9.run(BASE / "reserve", policies=POLICIES, extra_pins=pins)
    with patch.multiple(p13_boost, SOURCE=BASE / "reserve", OUTPUT=BASE / "persistence", POLICIES=OVERLAYS):
        p13_boost.run()


if __name__ == "__main__":
    run()
