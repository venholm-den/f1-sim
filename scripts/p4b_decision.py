"""Phase 4B offline screen: decision-focused projections, boost and transfer rules.

Every arm starts from the 5,711 local_yield path (Qwen4 opening value draft). Arms change only
post-opening untimed (fallback) weekends; opening and timed weekends are shared with the control.
Pre-registered in outputs/phase4b/plan.md. Never activates anything.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
from statistics import mean, median

import numpy as np

from scripts import audit57, cc57_form, challenge57, eb55, p3_local, p3_projection, robust_phase2, weight55
from src.fantasy_chip_strategy import _market
from src.fantasy_team import pick_teams

engine = challenge57.engine
YEARS = (2026, 2025, 2024)
DOWNSIDE = .5      # points per unit of downside semideviation
N_EFF = 3.         # outcomes behind a form projection, for the uncertainty shrink
MARGIN = 5.        # expected points required per paid transfer
TEAM_BLEND = .5    # constructor weight on its drivers' implied points
P3_PIN = "6137e839a516e23fd40f9b61f7a4753b9d4a1b06380e314a7738bbf299ce387d"


def arm(projection=(), boost=None, transfers=None, permute=None, lock=False):
    """lock: take the chip decision from the control projection; the arm chooses only the lineup."""
    return dict(projection=list(projection), boost=boost, transfers=transfers, permute=permute, lock=lock)


ARMS = {
    "local_yield": arm(),                                   # control, 5,711
    "ridge": arm(["ridge"]),                                # Phase 3 ridge on the new base (reference)
    "ridge_rank": arm(["ridge_rank"]),                      # ridge ordering, form magnitudes
    "downside": arm(["downside"]),
    "eb_shrink": arm(["eb_shrink"]),
    "team_sum": arm(["team_sum"]),
    "boost_median": arm(boost="median"),
    "boost_q25": arm(boost="q25"),
    "transfer_margin": arm(transfers="margin"),
    "transfer_gate": arm(transfers="gate"),                 # Qwen4 proposal (job ca974369480a)
    "risk_combo": arm(["downside", "team_sum"], transfers="margin"),
    # Nulls, never candidates.
    "null_permute1": arm(permute=1),
    "null_permute2": arm(permute=2),
    "null_permute3": arm(permute=3),
    "null_hold": arm(transfers="hold"),
}
NULLS = tuple(n for n in ARMS if n.startswith("null_"))
# Follow-up registered after r1 and the same-state split (outputs/phase4b/plan.md addendum 2).
LOCKED = {"local_yield": arm(),
          **{f"lock_{n}": dict(ARMS[n], lock=True) for n in ("ridge_rank", "ridge", "team_sum", "eb_shrink",
                                                              "downside")},
          "lock_null_permute1": dict(ARMS["null_permute1"], lock=True)}
SETS = dict(primary=ARMS, locked=LOCKED)


def deviations(week, reference):
    """Residual draws centred on the reference projection, per asset code."""
    base, residuals, _ = reference
    centre = {a["code"]: a["points"] for a in base["drivers"] + base["constructors"]}
    return {c: np.asarray(x, dtype=float) - centre[c] for c, x in residuals.items() if c in centre}


def team_of(asset):
    return asset["asset_id"].split("_")[0]


def ridge_rank(week, quote, prior, sprint):
    """Order assets by the ridge projection but keep form's sorted values per market."""
    ridge = p3_projection.project("pred_ridge", deepcopy(week), quote, prior, sprint)
    out = dict(week)
    for kind in ("drivers", "constructors"):
        values = sorted((a["points"] for a in week[kind]), reverse=True)
        order = sorted(ridge[kind], key=lambda a: (-a["points"], a["code"]))
        rank = {a["code"]: i for i, a in enumerate(order)}
        out[kind] = [dict(a, points=values[rank[a["code"]]]) for a in week[kind]]
    return out


def downside(week, dev):
    def semi(c):
        x = dev.get(c)
        return float(np.sqrt(np.mean(np.minimum(x, 0.) ** 2))) if x is not None and len(x) else 0.
    out = dict(week)
    for kind in ("drivers", "constructors"):
        out[kind] = [dict(a, points=a["points"] - DOWNSIDE * semi(a["code"])) for a in week[kind]]
    return out


def eb_shrink(week, dev):
    """Shrink each asset towards its market median in proportion to its own noise."""
    out = dict(week)
    for kind in ("drivers", "constructors"):
        rows = week[kind]
        pts = [a["points"] for a in rows]
        m = median(pts)
        noise = {a["code"]: float(np.var(dev[a["code"]])) / N_EFF if a["code"] in dev else 0. for a in rows}
        tau2 = max(float(np.var(pts)) - mean(noise.values()), 1e-6)
        out[kind] = [dict(a, points=m + (a["points"] - m) * tau2 / (tau2 + noise[a["code"]])) for a in rows]
    return out


def team_sum(week, quote, prior):
    """Blend each constructor with its drivers' projections scaled by the historical ratio."""
    ids = {a["code"]: a for a in quote}
    drivers = {}
    for a in week["drivers"]:
        if a["code"] in ids:
            drivers.setdefault(team_of(ids[a["code"]]), []).append(a["points"])
    num = den = 0.
    for field in prior[-24:]:
        by_team = {}
        for r in field.values():
            if r["asset_type"] == "driver" and r["actual_points"] is not None:
                by_team.setdefault(r["asset_id"].split("_")[0], []).append(r["actual_points"])
        for r in field.values():
            pair = by_team.get(r["asset_id"])
            if r["asset_type"] == "constructor" and r["actual_points"] is not None and pair:
                num += r["actual_points"]
                den += sum(pair)
    if den <= 0:
        return week
    ratio = num / den
    out = dict(week)
    out["constructors"] = [
        dict(a, points=(1 - TEAM_BLEND) * a["points"] + TEAM_BLEND * ratio * sum(drivers[a["code"]]))
        if len(drivers.get(a["code"], [])) == 2 else a for a in week["constructors"]]
    return out


def permute(week, seed, salt):
    out = dict(week)
    for i, kind in enumerate(("drivers", "constructors")):
        rows = sorted(week[kind], key=lambda a: a["code"])
        rng = np.random.default_rng([seed, *salt, i])
        values = rng.permutation([a["points"] for a in rows])
        by_code = {a["code"]: v for a, v in zip(rows, values)}
        out[kind] = [dict(a, points=float(by_code[a["code"]])) for a in week[kind]]
    return out


def capped(week, state, lineup, cap):
    """Best no-chip lineup with at most cap transfers, in the optimiser's lineup format."""
    ds, cs = _market(week["drivers"], week["constructors"])
    picks = pick_teams(ds, cs, current=state["current"], bank=state["bank"],
                       free_transfers=state["free_transfers"], max_transfers=cap, top=1)
    if not picks:
        return None
    pick = picks[0]
    points = {a["code"]: a["points"] for a in ds + cs}
    drivers = sorted(a["code"] for a in pick["drivers"])
    constructors = sorted(a["code"] for a in pick["constructors"])
    boost = max(drivers, key=lambda c: (points[c], c))
    moves = len(pick["transfers_in"])
    penalty = -10 * max(0, moves - state["free_transfers"])
    return dict(lineup, drivers=drivers, constructors=constructors, boost=boost, triple=None,
                transfers=moves, transfers_in=sorted(pick["transfers_in"]),
                transfers_out=sorted(pick["transfers_out"]), penalty=penalty, cost=pick["cost"],
                next_bank=pick["budget_left"], next_free=2 + int(moves < state["free_transfers"]),
                expected_net=round(sum(points[c] for c in drivers + constructors) + points[boost] + penalty, 6))


def apply_transfers(rule, week, state, lineup, dev=None):
    listed = {a["code"] for a in week["drivers"] + week["constructors"]}
    if not set(state["current"]) <= listed:
        return lineup  # an inactive held asset forces the optimiser's own repair
    free = state["free_transfers"]
    if rule == "hold":
        return capped(week, state, lineup, 0) or lineup
    if rule == "gate":
        # Keep the team unless the gain beats the standard error of the swapped assets' noise.
        moved = lineup["transfers_in"] + lineup["transfers_out"]
        if not moved:
            return lineup
        hold = capped(week, state, lineup, 0)
        spread = (sum(float(np.var(dev[c])) for c in moved if c in dev) / N_EFF) ** .5
        if hold and lineup["expected_net"] - hold["expected_net"] < spread:
            return hold
        return lineup
    paid = lineup["transfers"] - free
    if paid <= 0:
        return lineup
    alternative = capped(week, state, lineup, free)
    if alternative and lineup["expected_net"] - alternative["expected_net"] < MARGIN * paid:
        return alternative
    return lineup


def apply_boost(rule, week, lineup, dev):
    points = {a["code"]: a["points"] for a in week["drivers"]}
    q = 50 if rule == "median" else 25

    def score(c):
        x = dev.get(c)
        return points[c] + (float(np.percentile(x, q)) if x is not None and len(x) else 0.)

    chosen = max(lineup["drivers"], key=lambda c: (score(c), c))
    if chosen == lineup["boost"]:
        return lineup
    return dict(lineup, boost=chosen,
                expected_net=round(lineup["expected_net"] + points[chosen] - points[lineup["boost"]], 6))


def season(year, use_cache=True, anchor=None, set_name="primary"):
    """anchor: {round: (state, boost)} from the control path; every arm then decides from that state."""
    arms = SETS[set_name]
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
        if anchor:
            state, boost = deepcopy(anchor[rnd][0]), anchor[rnd][1]
        cfg = arms[policy]
        opening = not state["played"]
        timed = models is not None
        active = not opening and not timed and policy != "local_yield"
        key = (policy if active else None, json.dumps(state, sort_keys=True), boost)
        if use_cache and key in cache:
            return deepcopy(cache[key])
        if timed:
            result = engine.choose("opening_3", state, boost, quote, prior, events, rnd, last,
                                   challenge57.joint(models, weights, year, rnd), reference, rules)
            cache[key] = deepcopy(result)
            return result
        sprint = events[rnd]["sprint"]
        ref = engine.d.estimates(quote, prior, events[rnd])
        if opening:
            week = deepcopy(ref[0])
            for kind in ("driver", "constructor"):
                pool = [a for a in quote if a["asset_type"] == kind]
                values = p3_local.tilt(eb55.project("eb_plain", pool, prior, sprint),
                                       {a["code"]: a["price"] for a in pool})
                for asset in week[kind + "s"]:
                    asset["points"] = values[asset["code"]]
            source = "local_yield"
        else:
            week = cc57_form.project(cc57_form.PARAMS["form_own"], ref[0], quote, prior, sprint)
            source = "form_own"
        dev = deviations(week, ref)
        control_week = week
        if active:
            for step in cfg["projection"]:
                if step == "ridge":
                    week = p3_projection.project("pred_ridge", deepcopy(week), quote, prior, sprint)
                elif step == "ridge_rank":
                    week = ridge_rank(week, quote, prior, sprint)
                elif step == "downside":
                    week = downside(week, dev)
                elif step == "eb_shrink":
                    week = eb_shrink(week, dev)
                elif step == "team_sum":
                    week = team_sum(week, quote, prior)
            if cfg["permute"]:
                week = permute(week, cfg["permute"], (year, rnd))
            source = policy
        report = engine.hybrid_report(week, state, prior, last, ref)
        if active and cfg["lock"]:
            control = engine.hybrid_report(control_week, state, prior, last, ref)
            plan = engine.d.calendar(control, quote, prior, events, rnd, state, last)
        else:
            plan = engine.d.calendar(report, quote, prior, events, rnd, state, last)
        chip = plan["recommended"]
        team = report["baseline"] if not chip else next(
            a["lineup"] for a in report["alternatives"] if a["chip"] == chip)
        if active and not chip:
            if cfg["transfers"]:
                team = apply_transfers(cfg["transfers"], week, state, team, dev)
            if cfg["boost"]:
                team = apply_boost(cfg["boost"], week, team, dev)
            report = dict(report, baseline=team)
        result = report, dict(plan=plan, lineup=team, source=source, projection=week)
        cache[key] = deepcopy(result)
        return result

    return engine.replay(year, archive=eb55.ADAPTIVE, planners=dict.fromkeys(arms), chooser=choose,
                         fix_threshold=lambda p, h, n: eb55.threshold("fix_buffer", h, n))


def strip(row):
    return {k: row[k] for k in ("year", "round", "policy", "start", "held_boost", "chip", "end", "net")}


def validate_control(rows):
    phase3 = Path("outputs/phase3/local/replay.json")
    if engine.u.digest(phase3) != P3_PIN:
        raise ValueError("Phase 3 supplement changed")
    key = lambda r: (r["year"], r["round"])
    local = [r for r in json.loads(phase3.read_bytes())["decisions"] if r["policy"] == "local_yield"]
    mine = [r for r in rows if r["policy"] == "local_yield"]
    if [strip(r) for r in sorted(local, key=key)] != [strip(r) for r in sorted(mine, key=key)]:
        raise ValueError("local_yield control drifted from Phase 3")


def anchors(replay):
    rows = json.loads(Path(replay).read_bytes())["decisions"]
    out = {}
    for r in rows:
        if r["policy"] == "local_yield":
            out.setdefault(r["year"], {})[r["round"]] = (r["start"], r["held_boost"])
    return out


def same_state(replay, output, workers):
    """One-weekend counterfactuals: each arm's decision scored from the control's exact state."""
    output.mkdir(parents=True, exist_ok=False)
    held = anchors(replay)
    with ProcessPoolExecutor(workers) as pool:
        rows = [r for part in pool.map(season, YEARS, [True] * 3, [held[y] for y in YEARS]) for r in part]
    control = {(r["year"], r["round"]): r["net"] for r in rows if r["policy"] == "local_yield"}
    original = json.loads(Path(replay).read_bytes())["decisions"]
    if control != {(r["year"], r["round"]): r["net"] for r in original if r["policy"] == "local_yield"}:
        raise ValueError("Anchored control differs from its own path")
    (output / "replay.json").write_text(json.dumps(dict(activated=False, anchored_on=str(replay),
                                                        decisions=rows), allow_nan=False), encoding="utf8")
    import pandas as pd
    frame = pd.DataFrame([dict(policy=r["policy"], year=r["year"], round=r["round"], timing=r["timing"],
                               delta=r["net"] - control[(r["year"], r["round"])]) for r in rows])
    frame.to_csv(output / "same_state.csv", index=False)
    summary = frame.groupby(["policy", "year"]).delta.sum().unstack()
    summary["total"] = summary.sum(axis=1)
    summary["changed_weekends"] = frame[frame.delta != 0].groupby("policy").size()
    summary["wins"] = frame[frame.delta > 0].groupby("policy").size()
    summary["losses"] = frame[frame.delta < 0].groupby("policy").size()
    summary = summary.fillna(0).sort_values("total", ascending=False)
    summary.to_csv(output / "summary.csv")
    print(summary.to_string())


def run(output, workers, use_cache=True, set_name="primary"):
    pins = {robust_phase2.ARCHIVE: robust_phase2.PIN, challenge57.BASE: challenge57.PIN, **weight55.PINS}
    digest = engine.u.digest
    if any(digest(path) != value for path, value in pins.items()):
        raise ValueError("Input archive changed")
    modules = (p3_local, p3_projection, challenge57, cc57_form, eb55, weight55, robust_phase2, audit57,
               engine, engine.u, engine.d, engine.h)
    files = [Path(__file__), *(Path(m.__file__) for m in modules)]
    hashes = {str(p): digest(p) for p in [*pins, *files]}
    output.mkdir(parents=True, exist_ok=False)
    metadata = dict(activated=False, cache=use_cache, set=set_name, arms=SETS[set_name], downside=DOWNSIDE, n_eff=N_EFF,
                    margin=MARGIN, team_blend=TEAM_BLEND, hashes=hashes)
    (output / "protocol.json").write_text(json.dumps(metadata, indent=2), encoding="utf8")
    with ProcessPoolExecutor(workers) as pool:
        rows = [r for part in pool.map(season, YEARS, [use_cache] * 3, [None] * 3, [set_name] * 3)
                for r in part]
    validate_control(rows)
    if any(digest(Path(p)) != v for p, v in hashes.items()):
        raise ValueError("Inputs changed during replay")
    control = [r for r in json.loads(challenge57.BASE.read_bytes())["decisions"]
               if r["policy"] == challenge57.CONTROL]
    (output / "replay.json").write_text(json.dumps(dict(**metadata, decisions=control + rows),
                                                   allow_nan=False), encoding="utf8")
    annual = audit57.compare(output / "results", [output])
    annual["vs_5711"] = annual[2026] - annual.at["local_yield", 2026]
    annual.to_csv(output / "leaderboard.csv")
    print(annual.to_string())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, choices=(1, 2, 3), default=3)
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument("--set", choices=tuple(SETS), default="primary")
    parser.add_argument("--same-state", type=Path, help="replay.json whose local_yield states anchor every arm")
    args = parser.parse_args()
    if args.same_state:
        same_state(args.same_state, args.output, args.workers)
    else:
        run(args.output, args.workers, not args.no_cache, args.set)
