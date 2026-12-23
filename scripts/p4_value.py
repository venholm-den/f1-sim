"""Phase 4 offline screen: extend Qwen4's opening value tilt over the first weekends.

Pre-registered in outputs/phase4/plan.md before any challenger score was seen. Never activates
anything. Reuses the Phase 3 engine and the unchanged p3_local tilt formula.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
from statistics import median

import numpy as np

from scripts import audit57, cc57_form, challenge57, eb55, p3_local, robust_phase2, weight55

engine = challenge57.engine
d = engine.d
YEARS = (2026, 2025, 2024)
CAP = .15
VALUE = 1.  # points per $1m of extra team value per remaining weekend, fixed before the screen
BUDGET_ROUNDS = 5


def arm(horizon, scope=("driver", "constructor"), fade=None, tilt=True, budget=False,
        timed=True, holdwc=False, pooled=False, sign=1, shuffle=None, later=None):
    """later: asset types tilted after the opening weekend (default: same as scope)."""
    return dict(horizon=horizon, scope=list(scope), fade=fade, tilt=tilt, budget=budget,
                timed=timed, holdwc=holdwc, pooled=pooled, sign=sign, shuffle=shuffle,
                later=list(later or scope))


ARMS = {
    "form_own": arm(0),                       # control, 5,682
    "local_yield": arm(1),                    # control, 5,711
    "v3": arm(3),
    "v5": arm(5),
    "v5_fallback": arm(5, timed=False),
    "v5_fade": arm(5, fade="linear"),
    "v5_halflife": arm(5, fade="half"),        # Qwen4 proposal
    "v5_pooled": arm(5, pooled=True),          # Qwen4 proposal
    "v5_drivers": arm(5, scope=("driver",)),
    "v5_constructors": arm(5, scope=("constructor",)),
    "b5": arm(5, tilt=False, budget=True),
    "v5_budget": arm(5, budget=True),
    "v5_holdwc": arm(5, holdwc=True),
    # Null controls, never candidates: reversed tilt and the same adjustments shuffled among assets.
    "null_inverse": arm(5, sign=-1),
    **{f"null_shuffle{k}": arm(5, shuffle=k) for k in range(1, 6)},
}
# Post-hoc, declared after reading r1 (outputs/phase4/plan.md addendum). Never candidates.
EXPLORATORY = {
    "x_v2": arm(2),
    "x_v2_fallback": arm(2, timed=False),
    "x_open_con5": arm(5, later=("constructor",)),
    "x_open_con5_fallback": arm(5, later=("constructor",), timed=False),
}
SETS = dict(primary=ARMS, exploratory=dict(form_own=ARMS["form_own"], local_yield=ARMS["local_yield"],
                                           **EXPLORATORY))
CONTROLS = ("form_own", "local_yield")
NULLS = tuple(n for n in ARMS if n.startswith("null_"))


def strength(cfg, weekend):
    """Tilt cap for the team's n-th played weekend (1-based), or 0 outside the window."""
    if weekend > cfg["horizon"]:
        return 0.
    if cfg["fade"] == "linear":
        return CAP * (cfg["horizon"] - weekend + 1) / cfg["horizon"]
    if cfg["fade"] == "half":
        return CAP * .5 ** (weekend - 1)
    return CAP


def factors(values, prices, cap):
    """Multipliers from p3_local.tilt's formula with a variable cap."""
    ratios = {c: v / prices[c] for c, v in values.items()}
    centre = median(ratios.values())
    n = len(values) ** .5
    return {c: min(cap, max(-cap, (ratios[c] - centre) / n)) for c in values}


def tilt(values, prices, cap, sign=1, shuffle=None, salt=()):
    """p3_local.tilt exactly for the plain arm; otherwise reversed or shuffled nulls."""
    if cap == CAP and sign == 1 and shuffle is None:
        return p3_local.tilt(values, prices)
    adj = factors(values, prices, cap)
    if shuffle is not None:
        codes = sorted(adj)
        rng = np.random.default_rng([shuffle, *salt])
        adj = dict(zip(codes, rng.permutation([adj[c] for c in codes])))
    return {c: v * (1 + sign * adj[c]) for c, v in values.items()}


class PriceModel:
    """Next-weekend price change from points per million, fitted only on completed weekends."""

    def __init__(self, year):
        self.pairs = {}
        for season in (year - 1, year):
            data, market, _ = d.read_market(Path.cwd(), season)
            rounds = sorted(market)
            for a, b in zip(rounds, rounds[1:]):
                fa, fb = ({x["code"]: x for x in d.active(market[n])} for n in (a, b))
                result = d.outcomes(data, a, d.active(market[a]))
                rows = [(x["asset_type"], result[c]["actual_points"] / x["price"], fb[c]["price"] - x["price"])
                        for c, x in fa.items() if c in fb and c in result]
                # Season key orders the previous year first; b is when the change became visible.
                self.pairs[(season, b)] = rows
        self.year = year
        self.cache = {}

    def fit(self, rnd, kind):
        key = (rnd, kind)
        if key not in self.cache:
            rows = [(x, y) for (s, b), part in self.pairs.items()
                    if s < self.year or b <= rnd for t, x, y in part if t == kind]
            x, y = np.array(rows).T
            slope, intercept = np.polyfit(x, y, 1)
            self.cache[key] = float(slope), float(intercept)
        return self.cache[key]

    def bonus(self, rnd, kind, values, prices, rounds_left):
        slope, intercept = self.fit(rnd, kind)
        change = {c: intercept + slope * v / prices[c] for c, v in values.items()}
        centre = median(change.values())
        weeks = min(max(rounds_left - 1, 0), BUDGET_ROUNDS)
        return {c: v + VALUE * weeks * (change[c] - centre) for c, v in values.items()}


def adjust(cfg, week, quote, rnd, cap, rounds_left, prices_model):
    """Apply the arm's tilt and budget term to one projected week, per asset type."""
    week = deepcopy(week)
    prices = {a["code"]: a["price"] for a in quote}
    scope = cfg["later"] if rnd > 1 else cfg["scope"]  # every policy plays every round
    groups = [scope] if cfg["pooled"] else [[k] for k in scope]
    for kinds in groups:
        assets = [a for k in kinds for a in week[k + "s"] if a["code"] in prices]
        values = {a["code"]: a["points"] for a in assets}
        if not values:
            continue
        if cfg["tilt"]:
            values = tilt(values, prices, cap, cfg["sign"], cfg["shuffle"], (quote[0]["season"], rnd, len(kinds[0])))
        if cfg["budget"]:
            values = prices_model.bonus(rnd, kinds[0], values, prices, rounds_left)
        for a in assets:
            a["points"] = values[a["code"]]
    return week


def season(year, set_name="primary", use_cache=True):
    arms = SETS[set_name]
    weights = weight55.train()
    prices_model = PriceModel(year)
    cache = {}
    last_round = None

    def choose(policy, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner):
        nonlocal last_round
        if rnd != last_round:
            cache.clear()
            last_round = rnd
            if any(not cc57_form.before(field, (year, rnd)) for field in prior):
                raise ValueError("History overlaps the decision")
        cfg = arms[policy]
        weekend = state["played"] + 1
        cap = strength(cfg, weekend)
        opening = not state["played"]
        timed = models is not None
        active = cap > 0 or (cfg["budget"] and weekend <= cfg["horizon"])
        if timed and not cfg["timed"]:
            active = False
        signature = json.dumps(dict(cfg, cap=cap), sort_keys=True) if active else None
        holdwc = cfg["holdwc"] and active and not opening and not timed
        key = (signature, holdwc, json.dumps(state, sort_keys=True), boost)
        if use_cache and key in cache:
            return deepcopy(cache[key])
        if timed:
            joint = challenge57.joint(models, weights, year, rnd)
            if active:
                joint = {k: [adjust(cfg, weeks[0], quote, rnd, cap, state["rounds_left"], prices_model),
                             *weeks[1:]] for k, weeks in joint.items()}
            result = engine.choose("opening_3", state, boost, quote, prior, events, rnd, last,
                                   joint, reference, rules)
            cache[key] = deepcopy(result)
            return result
        sprint = events[rnd]["sprint"]
        ref = engine.d.estimates(quote, prior, events[rnd])
        if opening:
            week = deepcopy(ref[0])
            for kind in ("driver", "constructor"):
                pool = [a for a in quote if a["asset_type"] == kind]
                values = eb55.project("eb_plain", pool, prior, sprint)
                for asset in week[kind + "s"]:
                    asset["points"] = values[asset["code"]]
            source = "eb_plain"
        else:
            week = cc57_form.project(cc57_form.PARAMS["form_own"], ref[0], quote, prior, sprint)
            source = "form_own"
        if active:
            week = adjust(cfg, week, quote, rnd, cap, state["rounds_left"], prices_model)
            source = policy
        report = engine.hybrid_report(week, state, prior, last, ref)
        if holdwc:
            report = deepcopy(report)
            for a in report["alternatives"]:
                if a["chip"] == "wildcard":
                    a["available"] = False
        plan = engine.d.calendar(report, quote, prior, events, rnd, state, last)
        chip = plan["recommended"]
        team = report["baseline"] if not chip else next(
            a["lineup"] for a in report["alternatives"] if a["chip"] == chip)
        result = report, dict(plan=plan, lineup=team, source=source, projection=week)
        cache[key] = deepcopy(result)
        return result

    return engine.replay(year, archive=eb55.ADAPTIVE, planners=dict.fromkeys(arms), chooser=choose,
                         fix_threshold=lambda p, h, n: eb55.threshold("fix_buffer", h, n))


def strip(row):
    return {k: row[k] for k in ("year", "round", "policy", "start", "held_boost", "chip", "end", "net")}


def validate_controls(rows):
    """form_own must equal the archived 5,682 path and local_yield the Phase 3 supplement."""
    archived = [r for r in json.loads(robust_phase2.ARCHIVE.read_bytes())["decisions"]
                if r["policy"] == robust_phase2.BASELINE]
    mine = [r for r in rows if r["policy"] == "form_own"]
    key = lambda r: (r["year"], r["round"])
    if [strip(dict(r, policy="form_own")) for r in sorted(archived, key=key)] != \
            [strip(r) for r in sorted(mine, key=key)]:
        raise ValueError("form_own control drifted from the archived path")
    phase3 = Path("outputs/phase3/local/replay.json")
    if engine.u.digest(phase3) != P3_PIN:
        raise ValueError("Phase 3 supplement changed")
    local = [r for r in json.loads(phase3.read_bytes())["decisions"] if r["policy"] == "local_yield"]
    mine = [r for r in rows if r["policy"] == "local_yield"]
    if [strip(r) for r in sorted(local, key=key)] != [strip(r) for r in sorted(mine, key=key)]:
        raise ValueError("local_yield control drifted from Phase 3")


P3_PIN = "6137e839a516e23fd40f9b61f7a4753b9d4a1b06380e314a7738bbf299ce387d"


def run(output, workers, set_name="primary", use_cache=True):
    pins = {robust_phase2.ARCHIVE: robust_phase2.PIN, challenge57.BASE: challenge57.PIN, **weight55.PINS}
    digest = engine.u.digest
    if any(digest(path) != value for path, value in pins.items()):
        raise ValueError("Input archive changed")
    modules = (p3_local, challenge57, cc57_form, eb55, weight55, robust_phase2, audit57,
               engine, engine.u, engine.d, engine.h)
    files = [Path(__file__), *(Path(m.__file__) for m in modules)]
    hashes = {str(p): digest(p) for p in [*pins, *files]}
    output.mkdir(parents=True, exist_ok=False)
    metadata = dict(activated=False, set=set_name, cache=use_cache, arms=SETS[set_name], cap=CAP,
                    value=VALUE, hashes=hashes)
    (output / "protocol.json").write_text(json.dumps(metadata, indent=2), encoding="utf8")
    with ProcessPoolExecutor(workers) as pool:
        rows = [r for part in pool.map(season, YEARS, [set_name] * 3, [use_cache] * 3) for r in part]
    validate_controls(rows)
    if any(digest(Path(p)) != v for p, v in hashes.items()):
        raise ValueError("Inputs changed during replay")
    # audit57 checks the pinned joint reference path; include it unchanged as p3_local does.
    control = [r for r in json.loads(challenge57.BASE.read_bytes())["decisions"]
               if r["policy"] == challenge57.CONTROL]
    (output / "replay.json").write_text(json.dumps(dict(**metadata, decisions=control + rows),
                                                   allow_nan=False), encoding="utf8")
    score(output)


def score(output):
    annual = audit57.compare(output / "results", [output])
    annual["vs_best"] = annual[2026] - annual.at["local_yield", 2026]
    annual.to_csv(output / "leaderboard.csv")
    print(annual.to_string())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, choices=(1, 2, 3), default=3)
    parser.add_argument("--set", choices=tuple(SETS), default="primary")
    parser.add_argument("--no-cache", action="store_true", help="recompute every decision (check)")
    args = parser.parse_args()
    run(args.output, args.workers, args.set, not args.no_cache)
