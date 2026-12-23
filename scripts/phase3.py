"""Registered offline factorial screen against the pinned 5,682 Fantasy path."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import json
from math import isfinite
from pathlib import Path

from scripts import audit57, cc57_form, challenge57, eb55, robust_phase2, weight55
from scripts import p3_draft, p3_moves, p3_projection

engine = challenge57.engine
CONTROL = challenge57.CONTROL
FORM = robust_phase2.BASELINE
YEARS = (2026, 2025, 2024)


def policies():
    draft, pred, move = (m.POLICIES for m in (p3_draft, p3_projection, p3_moves))
    arms = {CONTROL: (None, None, None), FORM: (None, None, None)}
    for i, names in enumerate((draft, pred, move)):
        for name in names:
            arms[name] = tuple(name if i == j else None for j in range(3))
    a, b, c = draft[0], pred[0], move[0]
    arms.update(draft_pred=(a, b, None), draft_move=(a, None, c),
                pred_move=(None, b, c), all_three=(a, b, c))
    if len(arms) != 12:
        raise ValueError("Expected two controls and ten distinct challengers")
    return arms


def checked_projection(base, proposed):
    for kind in ("drivers", "constructors"):
        for old, new in zip(base[kind], proposed[kind], strict=True):
            if not isfinite(new["points"]) or dict(new, points=old["points"]) != old:
                raise ValueError("Projection changed asset identity or market")
    return proposed


def season(year):
    arms = policies()
    weights = weight55.train()
    cache = {}
    last_round = None

    def choose(policy, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner):
        nonlocal last_round
        if rnd != last_round:
            cache.clear()
            last_round = rnd
            if any(not cc57_form.before(field, (year, rnd)) for field in prior):
                raise ValueError("History overlaps the decision")
        draft, pred, move = arms[policy]
        opening = not state["played"]
        timed = models is not None
        # Identical holdings and active components imply identical inputs within this round.
        mode = ("opening", draft) if opening else ("timed",) if timed else (
            "fallback", policy == CONTROL, pred, move)
        key = (mode, json.dumps(state, sort_keys=True), boost)
        if key in cache:
            return deepcopy(cache[key])
        args = state, boost, quote, prior, events, rnd, last
        if opening and (not draft or timed):
            result = eb55.choose("eb_plain", *args, models, reference, rules)
        elif timed or policy == CONTROL:
            result = engine.choose("opening_3", *args, challenge57.joint(models, weights, year, rnd),
                                   reference, rules)
        else:
            sprint = events[rnd]["sprint"]
            ref = engine.d.estimates(quote, prior, events[rnd])
            if opening:
                week = deepcopy(ref[0])
                for kind in ("driver", "constructor"):
                    pool = [a for a in quote if a["asset_type"] == kind]
                    points = eb55.project("eb_plain", pool, prior, sprint)
                    for asset in week[kind + "s"]:
                        asset["points"] = points[asset["code"]]
                updated = p3_draft.project(draft, deepcopy(week), quote, prior, sprint)
                week = checked_projection(week, updated)
                source = draft
            else:
                week = cc57_form.project(FORM, ref[0], quote, prior, sprint)
                if pred:
                    updated = p3_projection.project(pred, deepcopy(week), quote, prior, sprint)
                    week = checked_projection(week, updated)
                source = pred or FORM
            report = engine.hybrid_report(week, state, prior, last, ref)
            plan = engine.d.calendar(report, quote, prior, events, rnd, state, last)
            chip = plan["recommended"]
            team = report["baseline"] if not chip else next(
                a["lineup"] for a in report["alternatives"] if a["chip"] == chip)
            if not opening and move and not chip and set(state["current"]) <= {a["code"] for a in quote}:
                team = p3_moves.choose(move, week, state, deepcopy(team), quote, prior, sprint)
                report["baseline"] = team
            result = report, dict(plan=plan, lineup=team, source=source, projection=week)
        cache[key] = deepcopy(result)
        return result

    return engine.replay(year, archive=eb55.ADAPTIVE, planners=dict.fromkeys(arms), chooser=choose,
                         fix_threshold=lambda p, h, n: eb55.threshold("fix_buffer", h, n))


def validate_controls(rows, expected):
    controls = [r for r in rows if r["policy"] in (CONTROL, FORM)]
    if controls != expected or len(controls) != 142:
        raise ValueError("Control paths changed")
    if set(r["policy"] for r in rows) != set(policies()):
        raise ValueError("Missing policy")


def run(output, workers):
    pins = {robust_phase2.ARCHIVE: robust_phase2.PIN, challenge57.BASE: challenge57.PIN, **weight55.PINS}
    digest = engine.u.digest
    if any(digest(path) != value for path, value in pins.items()):
        raise ValueError("Input archive changed")
    expected = [r for r in json.loads(robust_phase2.ARCHIVE.read_bytes())["decisions"]
                if r["policy"] in (CONTROL, FORM)]
    modules = (p3_draft, p3_projection, p3_moves, challenge57, cc57_form, eb55, weight55,
               robust_phase2, audit57, engine, engine.u, engine.d, engine.h)
    files = [Path(__file__), Path("scripts/audit_fantasy_2026.py"), *(Path(m.__file__) for m in modules)]
    hashes = {str(path): digest(path) for path in [*pins, *files]}
    output.mkdir(parents=True, exist_ok=False)
    metadata = dict(activated=False, arms=policies(), hashes=hashes)
    (output / "protocol.json").write_text(json.dumps(metadata, indent=2), encoding="utf8")
    with ProcessPoolExecutor(workers) as pool:
        rows = [r for part in pool.map(season, YEARS) for r in part]
    validate_controls(rows, expected)
    if any(digest(Path(p)) != value for p, value in hashes.items()):
        raise ValueError("Inputs changed during replay")
    (output / "replay.json").write_text(json.dumps(
        dict(**metadata, decisions=rows), allow_nan=False), encoding="utf8")
    annual = audit57.compare(output / "results", [output])
    annual["vs_form"] = annual[2026] - annual.at[FORM, 2026]
    annual["total_vs_form"] = annual["total"] - annual.at[FORM, "total"]
    annual.to_csv(output / "leaderboard.csv")
    print(annual.to_string())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, choices=(1, 2, 3), default=2)
    args = parser.parse_args()
    run(args.output, args.workers)
