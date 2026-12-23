"""Frozen Phase 4B inputs, chronological strategy screen with separate post-Q decisions."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import json
from math import exp
from pathlib import Path
from statistics import mean
from unittest.mock import patch

from scripts import audit57, challenge57, eb55, p4c_chips, p5_adaptive, p5_chips, p5_fix, weight55

engine = challenge57.engine
BASE = Path("outputs/phase4-final/rerun-4b/replay.json")
PIN = "4223a4557b32bfa529485293ebabe4bc4fe0f882479a81dc3c00703c6b541bfa"
CONTROLS = ("local_yield", "ridge_rank")


def policies():
    arms = {}
    for base in CONTROLS:
        arms[base] = (base, None, False)
        arms[base + "_fix"] = (base, None, True)
        for planner in (*p5_chips.POLICIES, "peak"):
            arms[base + "_" + planner] = (base, planner, False)
        arms[base + "_joint"] = (base, "chip_recourse", True)
    for selector in (*p5_adaptive.POLICIES, "error_blend", "local_gate"):
        arms[selector] = (selector, None, False)
        arms[selector + "_joint"] = (selector, "chip_recourse", True)
    return arms


def local_weight(gaps):
    """Shrink the last four paired error differences by their spread and a one-point margin."""
    from statistics import pstdev
    if not gaps:
        return 0.
    recent = gaps[-4:]
    advantage = max(0., mean(recent) - 1.)
    return advantage / (1. + advantage + pstdev(recent))


def blend(form, ridge, history, gate):
    result = deepcopy(form)
    for kind in ("drivers", "constructors"):
        def error(week, actual):
            return mean(abs(a["points"] - actual[a["code"]]) for a in week[kind])
        gaps = [error(f, actual) - error(r, actual) for f, r, actual in history]
        weight = local_weight(gaps) if gate else 1 / (1 + exp(-mean(gaps))) if gaps else .5
        values = {a["code"]: a["points"] for a in ridge[kind]}
        for asset in result[kind]:
            asset["points"] += weight * (values[asset["code"]] - asset["points"])
    return result


def peak(report, base):
    """Qwen4's same-chip dominance rule. Retain assignment across eligible slots."""
    now, *future = deepcopy(base["gains"])
    for chip in now:
        if chip != "final_fix" and any(row.get(chip, 0) > now[chip] for row in future):
            now[chip] = 0.
    return dict(p4c_chips.plan_from(report, now, future), gains=[now, *future])


def season(year):
    arms = policies()
    weights = weight55.train()
    frozen = json.loads(BASE.read_bytes())["decisions"]
    expected = {(r["policy"], r["round"]): r for r in frozen
                if r["year"] == year and r["policy"] in CONTROLS}
    history, log = [], []
    cache, forecasts = {}, {}
    last_round = 0
    post_q = engine.d.after_qualifying
    active_policy = None

    def threshold(policy, hurdle, left):
        nonlocal active_policy
        active_policy = policy
        if hurdle is None:
            return None
        return p5_fix.threshold(hurdle, left) if arms[policy][2] else eb55.threshold("fix_buffer", hurdle, left)

    def fix(report, event, field, prior, last):
        method = p5_fix.after_qualifying if arms[active_policy][2] else post_q
        proposal = method(report, event, field, prior, last)
        log.append(dict(year=year, round=report["played"]+1, policy=active_policy, proposal=proposal))
        return proposal

    def choose(policy, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner):
        nonlocal last_round
        if rnd != last_round:
            if any((a["season"], a["round"]) >= (year, rnd) for field in prior for a in field.values()):
                raise ValueError("Settlement overlaps decision")
            if last_round > 1 and expected["local_yield", last_round]["timing"] != "timed":
                actual = {c: a["actual_points"] for c, a in prior[-1].items()}
                history.append(tuple(expected[p, last_round]["projection"] for p in CONTROLS) + (actual,))
            last_round = rnd
            cache.clear()
            forecasts.clear()
        selector, calendar, _ = arms[policy]
        carry = (json.dumps(state, sort_keys=True), boost)
        if models is not None:
            if carry not in cache:
                cache[carry] = engine.choose("opening_3", state, boost, quote, prior, events, rnd, last,
                                             challenge57.joint(models, weights, year, rnd), reference, rules)
            return deepcopy(cache[carry])
        if rnd == 1:
            selector = "local_yield"
        if selector not in forecasts:
            form, ridge = (expected[p, rnd]["projection"] for p in CONTROLS)
            if selector in CONTROLS:
                week = expected[selector, rnd]["projection"]
            elif selector in p5_adaptive.POLICIES:
                week = p5_adaptive.select(selector, form, ridge, history)
            else:
                week = blend(form, ridge, history, selector == "local_gate")
            forecasts[selector] = week, json.dumps(week, sort_keys=True)
        week, signature = forecasts[selector]
        key = (carry, signature)
        if key not in cache:
            ref = engine.d.estimates(quote, prior, events[rnd])
            report = engine.hybrid_report(week, state, prior, last, ref)
            cache[key] = report, engine.d.calendar(report, quote, prior, events, rnd, state, last)
        report, base = cache[key]
        plan = base
        if calendar == "peak":
            plan = peak(report, base)
        elif calendar:
            plan = p5_chips.adjust(calendar, report, base, week, prior, events[rnd]["sprint"])
        chip = plan["recommended"]
        team = report["baseline"] if not chip else next(
            a["lineup"] for a in report["alternatives"] if a["chip"] == chip)
        source = expected[selector, rnd]["source"] if selector in CONTROLS else selector
        return report, dict(plan=plan, lineup=team, source=source, projection=week)

    with patch.object(engine.d, "after_qualifying", fix):
        rows = engine.replay(year, archive=eb55.ADAPTIVE, planners=dict.fromkeys(arms),
                             chooser=choose, fix_threshold=threshold)
    for r in rows:
        if r["policy"] in CONTROLS and r != expected[r["policy"], r["round"]]:
            raise ValueError(f"Control drift {year} {r['policy']} {r['round']}")
    return rows, log


def run(output):
    pins = {BASE: PIN, challenge57.BASE: challenge57.PIN, **weight55.PINS}
    digest = engine.u.digest
    if any(digest(p) != h for p, h in pins.items()):
        raise ValueError("Input drift")
    modules = (p5_adaptive, p5_chips, p5_fix, p4c_chips, engine, engine.d, engine.h, engine.u,
               weight55, challenge57, eb55, audit57)
    hashes = {str(p): digest(p) for p in [*pins, Path(__file__), *(Path(m.__file__) for m in modules)]}
    output.mkdir(exist_ok=False, parents=True)
    info = dict(activated=False, hashes=hashes, arms=policies())
    def save(name, obj):
        (output / name).write_text(json.dumps(obj, allow_nan=False, indent=2), encoding="utf8")
    save("protocol.json", info)
    with ProcessPoolExecutor(2) as pool:
        parts = list(pool.map(season, (2024, 2025)))
    save("earlier.json", parts)
    parts.append(season(2026))
    if any(digest(Path(p)) != h for p, h in hashes.items()):
        raise ValueError("Inputs changed")
    rows = [row for season_rows, _ in parts for row in season_rows]
    control = [r for r in json.loads(challenge57.BASE.read_bytes())["decisions"]
               if r["policy"] == challenge57.CONTROL]
    save("replay.json", dict(**info, decisions=control + rows))
    save("fix.json", [item for _, log in parts for item in log])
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
