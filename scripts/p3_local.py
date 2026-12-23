"""Supplementary local-model proposals. Keep the primary screen unchanged."""
import argparse
from copy import deepcopy
import json
from math import inf, sqrt
from pathlib import Path
from statistics import median

from scripts import audit57, cc57_form, challenge57, eb55, robust_phase2, weight55

engine = challenge57.engine
ARMS = {"local_yield": (True, False), "local_flat": (False, True), "local_both": (True, True)}


def tilt(values, prices):
    """Qwen4's points per million tilt, bounded separately for each market."""
    ratios = {code: points / prices[code] for code, points in values.items()}
    centre = median(ratios.values())
    return {code: points * (1 + min(.15, max(-.15, (ratios[code] - centre) / sqrt(len(values)))))
            for code, points in values.items()}


def season(year):
    weights = weight55.train()
    cache = {}

    def choose(policy, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner):
        yield_draft, flat = ARMS[policy]
        if models is not None:
            return engine.choose("opening_3", state, boost, quote, prior, events, rnd, last,
                                 challenge57.joint(models, weights, year, rnd), reference, rules)
        opening = not state["played"]
        key = (rnd, yield_draft if opening else flat, json.dumps(state, sort_keys=True), boost)
        if key in cache:
            return deepcopy(cache[key])
        sprint = events[rnd]["sprint"]
        ref = engine.d.estimates(quote, prior, events[rnd])
        if opening:
            week = deepcopy(ref[0])
            for kind in ("driver", "constructor"):
                pool = [a for a in quote if a["asset_type"] == kind]
                values = eb55.project("eb_plain", pool, prior, sprint)
                if yield_draft:
                    values = tilt(values, {a["code"]: a["price"] for a in pool})
                for asset in week[kind+"s"]:
                    asset["points"] = values[asset["code"]]
            source = "local_yield" if yield_draft else "eb_plain"
        else:
            # Gemma's equal-age residual average with the same small-sample shrinkage.
            params = cc57_form.PARAMS["form_own"]
            week = cc57_form.project(dict(params, half=inf) if flat else params, ref[0], quote, prior, sprint)
            source = "local_flat" if flat else "form_own"
        report = engine.hybrid_report(week, state, prior, last, ref)
        plan = engine.d.calendar(report, quote, prior, events, rnd, state, last)
        chip = plan["recommended"]
        team = report["baseline"] if not chip else next(
            a["lineup"] for a in report["alternatives"] if a["chip"] == chip)
        result = report, dict(plan=plan, lineup=team, source=source, projection=week)
        cache[key] = deepcopy(result)
        return result

    return engine.replay(year, archive=eb55.ADAPTIVE, planners=dict.fromkeys(ARMS), chooser=choose,
                         fix_threshold=lambda p, h, n: eb55.threshold("fix_buffer", h, n))


def run(output):
    pins = {robust_phase2.ARCHIVE: robust_phase2.PIN, challenge57.BASE: challenge57.PIN, **weight55.PINS}
    digest = engine.u.digest
    if any(digest(path) != value for path, value in pins.items()):
        raise ValueError("Archive drift")
    files = [Path(__file__), *(Path(m.__file__) for m in (
        challenge57, cc57_form, eb55, weight55, engine, engine.u, engine.d, engine.h, audit57))]
    hashes = {str(p): digest(p) for p in [*pins, *files]}
    output.mkdir(parents=True, exist_ok=False)
    rows = [r for year in (2026, 2025, 2024) for r in season(year)]
    if any(digest(Path(p)) != v for p, v in hashes.items()):
        raise ValueError("Changed inputs")
    # Reuse the pinned joint ledger for the audit. The main screen separately replays it.
    control = [r for r in json.loads(challenge57.BASE.read_bytes())["decisions"]
               if r["policy"] == challenge57.CONTROL]
    (output / "replay.json").write_text(json.dumps(dict(
        activated=False, hashes=hashes, arms=ARMS, decisions=control+rows), allow_nan=False), encoding="utf8")
    print(audit57.compare(output / "results", [output]).to_string())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output)
