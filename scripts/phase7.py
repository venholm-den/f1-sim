"""Phase 7 offline pre-lock DRS and adaptive cash reserve screen."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import json
from pathlib import Path

from scripts import audit57, challenge57, eb55, p7_boost, p7_flex, phase6, weight55

engine = phase6.engine
BASE = Path("outputs/phase6/r1/replay.json")
PIN = "48043ef1c614350f95c9cfcdbd263428c4989287156bc5e1f278f1976dfcab2f"
PACE = "ridge_rank_pace"
CONTROLS = ("local_yield", "local_yield_flex", PACE)


def policies():
    arms = {p: (p, "fixed" if p.endswith("_flex") else "", "") for p in CONTROLS}
    for plan in ("fixed", "adaptive", "local"):
        arms["pace_" + plan] = (PACE, plan, "")
    for method in ("median", "claude", "qwen"):
        arms["pace_" + method] = (PACE, "", method)
        arms["adaptive_" + method] = (PACE, "adaptive", method)
    return arms


def ewma(values, low, high):
    avg = None
    for x in values:
        value = min(high, max(low, x))
        avg = value if avg is None else .75 * avg + .25 * value
    return avg


def select(method, team, week, prior, sprint, held, predictions):
    if method == "median":
        return p7_boost.pick(team, week, prior, sprint)
    projected = {a["code"]: a["points"] for a in week["drivers"]}
    scores = {}
    for code in team["drivers"]:
        history = [field[code] for field in prior if code in field
                   and field[code]["season"] == week["season"] and field[code]["actual_points"] is not None]
        if any(a["round"] >= week["round"] for a in history):
            raise ValueError("Unsettled history")
        score = projected[code]
        if history and method == "claude":
            ordinary = ewma([a["actual_points"] - (a["sprint_points"] or 0) for a in history], -10, 40)
            extra = ewma([a["sprint_points"] for a in history if a["sprint_points"] is not None], -5, 15)
            score = .7 * score + .3 * (ordinary + ((extra or 0) if sprint else 0))
        elif method == "qwen":
            pairs = [(predictions[a["round"]][code], a["actual_points"]) for a in history
                     if code in predictions[a["round"]]]
            n = max(1, len(pairs))
            upside = sum(y-x for x,y in pairs) / (10*n)
            score = .7 * sum(x for x,_ in pairs) / n + .3 * min(1., max(-1., upside))
        scores[code] = score
    ranked = sorted(scores, key=lambda c: (-scores[c], c))
    triple = ranked.pop(0) if team["triple"] else None
    if method == "claude" and held in ranked and scores[ranked[0]] - scores[held] < 3:
        return held, triple
    return ranked[0], triple


def season(year):
    arms = policies()
    weights = weight55.train()
    frozen = json.loads(BASE.read_bytes())["decisions"]
    expected = {(r["policy"], r["round"]): r for r in frozen
                if r["year"] == year and r["policy"] in CONTROLS}
    cache, predictions = {}, {}
    last_round = 0

    def choose(policy, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner):
        nonlocal last_round
        if rnd != last_round:
            if any((a["season"], a["round"]) >= (year, rnd) for field in prior for a in field.values()):
                raise ValueError("Settlement overlaps decision")
            cache.clear()
            last_round = rnd
        base, mode, method = arms[policy]
        carry = json.dumps(state, sort_keys=True)
        sprint = events[rnd]["sprint"]
        if models is not None:
            joint = challenge57.joint(models, weights, year, rnd)
            key = (carry, boost)
            if key not in cache:
                cache[key] = engine.choose("opening_3", state, boost, quote, prior, events, rnd, last,
                                            joint, reference, rules)
            report, row = deepcopy(cache[key])
            week = joint["equal"][0]
        else:
            frozen = expected[base, rnd]
            week = frozen["projection"]
            utility = week
            if rnd > 1 and mode == "fixed":
                utility = phase6.flex(week, state["rounds_left"])
            elif rnd > 1 and mode == "adaptive":
                utility = p7_flex.adjust(dict(week, season=year), state, prior, sprint)
                utility.pop("season")
            elif rnd > 1 and mode == "local" and state["rounds_left"] > 1:
                utility = deepcopy(week)
                for asset in utility["drivers"] + utility["constructors"]:
                    asset["points"] -= .15 * asset["price"] + state["rounds_left"] / 20
            key = (carry, json.dumps(utility, sort_keys=True))
            if key not in cache:
                ref = engine.d.estimates(quote, prior, events[rnd])
                report = engine.hybrid_report(utility, state, prior, last, ref)
                cache[key] = report, engine.d.calendar(report, quote, prior, events, rnd, state, last)
            report, calendar = deepcopy(cache[key])
            chip = calendar["recommended"]
            team = report["baseline"] if not chip else next(
                a["lineup"] for a in report["alternatives"] if a["chip"] == chip)
            row = dict(plan=calendar, lineup=team, projection=week, source=frozen["source"])
        if base == PACE:
            predictions[rnd] = {a["code"]: a["points"] for a in week["drivers"]}
        team = row["lineup"]
        if method and rnd > 1 and team["chip"] != "autopilot":
            row["original_boost"] = [team["boost"], team["triple"]]
            dated = dict(week, season=year, round=rnd)
            team["boost"], team["triple"] = select(method, team, dated, prior, sprint, boost, predictions)
            if not team["chip"]:
                report["baseline"] = team
            else:
                next(a for a in report["alternatives"] if a["chip"] == team["chip"])["lineup"] = team
        return report, row

    rows = engine.replay(year, archive=eb55.ADAPTIVE, planners=dict.fromkeys(arms),
                         chooser=choose, fix_threshold=lambda p, h, left: None if h is None else eb55.threshold("fix_buffer", h, left))
    for r in rows:
        if r["policy"] in CONTROLS and r != expected[r["policy"], r["round"]]:
            raise ValueError(f"Control drift {year} {r['policy']} {r['round']}")
    return rows


def run(output):
    pins = {BASE: PIN, challenge57.BASE: challenge57.PIN, **weight55.PINS}
    digest = engine.u.digest
    if any(digest(p) != h for p, h in pins.items()):
        raise ValueError("Input drift")
    modules = (p7_boost, p7_flex, phase6, engine, engine.d, engine.h, engine.u,
               weight55, challenge57, eb55, audit57)
    hashes = {str(p): digest(p) for p in [*pins, Path(__file__), *(Path(m.__file__) for m in modules)]}
    output.mkdir(exist_ok=False, parents=True)
    info = dict(activated=False, hashes=hashes, arms=policies())
    def save(name, obj):
        (output / name).write_text(json.dumps(obj, allow_nan=False, indent=2), encoding="utf8")
    save("protocol.json", info)
    with ProcessPoolExecutor(3) as pool:
        jobs = [pool.submit(season, y) for y in (2024, 2025, 2026)]
        parts = [j.result() for j in jobs]
    save("earlier.json", parts[:2])
    if any(digest(Path(p)) != h for p, h in hashes.items()):
        raise ValueError("Inputs changed")
    rows = [row for season_rows in parts for row in season_rows]
    control = [r for r in json.loads(challenge57.BASE.read_bytes())["decisions"]
               if r["policy"] == challenge57.CONTROL]
    save("replay.json", dict(**info, decisions=control + rows))

    annual = audit57.compare(output / "results", [output]).drop(challenge57.CONTROL)
    for year in (2024, 2025, 2026):
        annual[f"delta_{year}"] = annual[year] - annual.at["local_yield", year]
    annual = annual.drop(columns=["delta", "total_delta", "vs_target"])
    annual["eligible"] = (annual.delta_2024 >= 0) & (annual.delta_2025 >= 0) & (annual.delta_2026 > 0)
    annual["above_6000"] = annual[2026] > 6000
    annual.to_csv(output / "leaderboard.csv")
    print(annual.to_string())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output)
