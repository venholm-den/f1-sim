"""Phase 6 frozen chronological fallback and purchasing power screen."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import json
from pathlib import Path

from scripts import audit57, challenge57, eb55, p6_forecast, p6_value, phase5, weight55

engine = phase5.engine
BASE = Path("outputs/phase5/r1/replay.json")
PIN = "c1237daa0db3ffec488d370c7eb2407537ba6061a550d0f9c5a7b2d8e9c8272e"
CONTROLS = phase5.CONTROLS


def policies():
    arms = {}
    for base in CONTROLS:
        for suffix in ("", "_pace", "_growth", "_pace_growth", "_flex"):
            arms[base + suffix] = (base, suffix)
    arms["equal_mean"] = ("equal_mean", "")
    return arms


def season(year):
    arms = policies()
    weights = weight55.train()
    frozen = json.loads(BASE.read_bytes())["decisions"]
    expected = {(r["policy"], r["round"]): r for r in frozen
                if r["year"] == year and r["policy"] in CONTROLS}
    cache = {}
    last_round = 0

    def choose(policy, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner):
        nonlocal last_round
        if rnd != last_round:
            print(year, rnd, flush=True)
            if any((a["season"], a["round"]) >= (year, rnd) for field in prior for a in field.values()):
                raise ValueError("Settlement overlaps decision")
            cache.clear()
            last_round = rnd
        carry = (json.dumps(state, sort_keys=True), boost)
        if models is not None:
            if carry not in cache:
                cache[carry] = engine.choose("opening_3", state, boost, quote, prior, events, rnd, last,
                                             challenge57.joint(models, weights, year, rnd), reference, rules)
            return deepcopy(cache[carry])
        base, mode = arms[policy]
        if rnd == 1:
            base, mode = "local_yield", ""
        sprint = events[rnd]["sprint"]
        left = state["rounds_left"]
        if base == "equal_mean":
            week = phase5.blend(*(expected[p, rnd]["projection"] for p in CONTROLS), [], False)
        else:
            week = expected[base, rnd]["projection"]
        if "pace" in mode:
            week = p6_forecast.adjust(dict(week, season=year), prior, sprint)
            week.pop("season")
        utility = week
        if "growth" in mode:
            utility = p6_value.adjust(dict(week, season=year), prior, sprint, left)
            utility.pop("season")
        if mode == "_flex":
            utility = flex(week, left)
        key = (carry, json.dumps(utility, sort_keys=True))
        if key not in cache:
            ref = engine.d.estimates(quote, prior, events[rnd])
            report = engine.hybrid_report(utility, state, prior, last, ref)
            cache[key] = report, engine.d.calendar(report, quote, prior, events, rnd, state, last)
        report, plan = cache[key]
        chip = plan["recommended"]
        team = report["baseline"] if not chip else next(
            a["lineup"] for a in report["alternatives"] if a["chip"] == chip)
        source = expected[base, rnd]["source"] if policy in CONTROLS else policy
        return report, dict(plan=plan, lineup=team, source=source, projection=week)

    rows = engine.replay(year, archive=eb55.ADAPTIVE, planners=dict.fromkeys(arms),
                         chooser=choose, fix_threshold=lambda p, h, left: None if h is None else eb55.threshold("fix_buffer", h, left))
    for r in rows:
        if r["policy"] in CONTROLS and r != expected[r["policy"], r["round"]]:
            raise ValueError(f"Control drift {year} {r['policy']} {r['round']}")
    return rows


def flex(week, left):
    """Qwen4 option term. Charge 0.1 points per million for up to four later rounds."""
    result = deepcopy(week)
    for asset in result["drivers"] + result["constructors"]:
        asset["points"] -= .1 * min(4, left - 1) * asset["price"]
    return result


def run(output):
    pins = {BASE: PIN, challenge57.BASE: challenge57.PIN, **weight55.PINS}
    digest = engine.u.digest
    if any(digest(p) != h for p, h in pins.items()):
        raise ValueError("Input drift")
    modules = (p6_forecast, p6_value, phase5, engine, engine.d, engine.h, engine.u,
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
