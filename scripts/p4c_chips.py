"""Phase 4C offline screen: dynamic chip planner, Final Fix rules and wildcard team value.

Bases: local_yield (5,711) and ridge_rank (Phase 4B, 5,885 in 2026 but failed 2024/25). Planner changes act
on untimed weekends (the timed engine recomputes its own calendar); Final Fix rules act on every weekend.
Every post-qualifying Final Fix assessment is logged with the information it used. Never activates anything.
Pre-registered in outputs/phase4c/plan.md.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from datetime import timedelta
import json
from pathlib import Path

import numpy as np

from scripts import audit57, cc57_form, challenge57, eb55, p3_local, p4b_decision, robust_phase2, weight55
from scripts.six_chip_replay import instant
from src.fantasy_chip_calendar import schedule
from src.fantasy_season_policy import reserve

engine = challenge57.engine
YEARS = (2026, 2025, 2024)
WC_WEEKS = 1.75     # wildcard value persists: 1 + 0.5 + 0.25 of its one-week gain
DISCOUNT = .95      # per-weekend discount on estimated future chip gains
SD_Z = .5           # uncertainty reserve: z x sd of the chip's gain over residual draws
LOW_FIX = 5.        # fixed Final Fix threshold
SHUFFLE = .5        # null: this week's chip gains x U(1-0.5, 1+0.5)
P4B = Path("outputs/phase4b/r1/replay.json")


def arm(base="local_yield", fix="buffer", cal=(), wc_value=False, shuffle=None, blind=False):
    return dict(base=base, fix=fix, cal=list(cal), wc_value=wc_value, shuffle=shuffle, blind=blind)


ARMS = {
    "local_yield": arm(),                                   # control, 5,711
    "ff_plain": arm(fix="plain"),
    "ff_decay": arm(fix="decay"),
    "ff_low5": arm(fix="low5"),
    "cal_discount": arm(cal=["discount"]),
    "cal_reserve": arm(cal=["reserve"]),
    "cal_sd": arm(cal=["sd"]),
    "cal_se_gate": arm(cal=["se_gate"]),                    # Qwen4 (912a6be94dc3)
    "wc_multi": arm(cal=["wc_multi"]),
    "wc_value": arm(wc_value=True),
    "combo": arm(fix="decay", cal=["sd", "wc_multi"], wc_value=True),
    "rr": arm(base="ridge_rank"),                           # reference: Phase 4B ridge_rank path
    "rr_ff_decay": arm(base="ridge_rank", fix="decay"),
    "rr_wc_multi": arm(base="ridge_rank", cal=["wc_multi"]),
    "rr_combo": arm(base="ridge_rank", fix="decay", cal=["sd", "wc_multi"], wc_value=True),
    # Nulls and references, never candidates.
    "null_nofix": arm(fix="never"),
    "null_shuffle1": arm(cal=["shuffle"], shuffle=1),
    "null_shuffle2": arm(cal=["shuffle"], shuffle=2),
    "null_fixblind": arm(fix="low5", blind=True),           # Gemma (159e43974a2c): Fix without qualifying
}


def fix_rule(rule, hurdle, rounds_left):
    if hurdle is None or rule == "never":
        return None
    if rule == "buffer":
        return eb55.threshold("fix_buffer", hurdle, rounds_left)
    if rule == "plain":
        return eb55.threshold("fix_control", hurdle, rounds_left)
    if rule == "decay":
        return eb55.threshold("fix_decay", hurdle, rounds_left)
    if rule == "low5":
        return LOW_FIX
    raise ValueError(rule)


def score(lineup, values):
    bonus = max(values[c] for c in lineup["drivers"]) if lineup.get("chip") == "autopilot" else values[lineup["boost"]]
    if lineup.get("triple"):
        bonus += 2 * values[lineup["triple"]]
    return sum(values[c] for c in lineup["drivers"] + lineup["constructors"]) + bonus


def gain_sd(report, week, dev):
    """Spread of each available chip's gain over the baseline across the 12 residual draws."""
    points = {a["code"]: a["points"] for a in week["drivers"] + week["constructors"]}
    base = report["baseline"]
    out = {}
    for alt in report["alternatives"]:
        if not alt["available"] or alt["chip"] == "final_fix":
            continue
        lineup = alt["lineup"]
        codes = set(lineup["drivers"] + lineup["constructors"] + base["drivers"] + base["constructors"])
        diffs = []
        for k in range(12):
            values = {c: points.get(c, -10000.) + (dev[c][k] if c in dev and len(dev[c]) > k else 0.)
                      for c in codes}
            floored = {c: max(0., v) for c, v in values.items()} if alt["chip"] == "no_negative" else values
            diffs.append(score(lineup, floored) - score(base, values))
        out[alt["chip"]] = float(np.std(diffs))
    return out


def calendar(cfg, report, quote, prior, events, rnd, state, last, week, dev, salt):
    """engine.d.calendar with the arm's adjustments; identical to it when cfg['cal'] is empty."""
    base = engine.d.calendar(report, quote, prior, events, rnd, state, last)
    if not cfg["cal"]:
        return base
    now, *future = deepcopy(base["gains"])
    if "wc_multi" in cfg["cal"]:
        for g in [now, *future]:
            if "wildcard" in g:
                g["wildcard"] *= WC_WEEKS
    if "discount" in cfg["cal"]:
        future = [{c: v * DISCOUNT ** (k + 1) for c, v in g.items()} for k, g in enumerate(future)]
    if "reserve" in cfg["cal"]:
        now = {c: v - (reserve(c, report["rounds_left"]) if c != "final_fix" else 0.) for c, v in now.items()}
    if "sd" in cfg["cal"]:
        spread = gain_sd(report, week, dev)
        now = {c: v - SD_Z * spread.get(c, 0.) for c, v in now.items()}
    if "se_gate" in cfg["cal"]:
        spread = gain_sd(report, week, dev)
        now = {c: (0. if spread.get(c, 0.) > .5 * v else v) for c, v in now.items()}
    if "shuffle" in cfg["cal"]:
        rng = np.random.default_rng([cfg["shuffle"], *salt])
        now = {c: v * (1 + SHUFFLE * (2 * rng.random() - 1)) for c, v in sorted(now.items())}
    return dict(plan_from(report, now, future), gains=[now, *future])


def plan_from(report, now, future):
    """src.fantasy_chip_calendar.plan_calendar with this week's gains supplied explicitly."""
    if len(future) + 1 != report["rounds_left"]:
        raise ValueError("Supply the full remaining schedule")
    used = report["used"]
    path = schedule([now, *future], used)
    opening = path["chips"][0]
    action = None if opening == "final_fix" else opening
    hurdle = None
    if action is None and report["played"] and "final_fix" not in used:
        hurdle = round(schedule(future, used)["total"] - schedule(future, [*used, "final_fix"])["total"], 6)
    return dict(path, recommended=action, post_q_hurdle=hurdle)


def season(year, use_cache=True):
    weights = weight55.train()
    cache = {}
    last_round = None
    probe = dict(policy=None)
    fixlog = []
    original = engine.d.after_qualifying

    def logged(report, event, field, prior, last):
        times = event["start_times"]
        end = instant(times["qualifying"]) + timedelta(hours=2)
        cutoff = instant(times["race"]) - timedelta(hours=1)
        timing_ok = not (end > cutoff or (event["sprint"] and instant(times["sprint"]) + timedelta(hours=1) > cutoff))
        if probe["policy"] and ARMS[probe["policy"]]["blind"]:
            field = [dict(a, qualifying_points=0.) if a["asset_type"] == "driver" else a for a in field]
        fix = original(report, event, field, prior, last)
        fixlog.append(dict(year=year, round=report["played"] + 1, policy=probe["policy"],
                           threshold=probe["threshold"], timing_ok=timing_ok, qualifying_end=end.isoformat(),
                           decision_at=cutoff.isoformat(),
                           incoming=fix and fix["incoming"], outgoing=fix and fix["outgoing"],
                           expected=fix and fix["expected_gain_remaining"],
                           price_delta=fix and fix["price_delta"]))
        return fix

    engine.d.after_qualifying = logged

    def threshold(policy, hurdle, rounds_left):
        value = fix_rule(ARMS[policy]["fix"], hurdle, rounds_left)
        probe.update(policy=policy, threshold=value)
        return value

    def choose(policy, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner):
        nonlocal last_round
        if rnd != last_round:
            cache.clear()
            last_round = rnd
            if any(not cc57_form.before(field, (year, rnd)) for field in prior):
                raise ValueError("History overlaps the decision")
        cfg = ARMS[policy]
        opening = not state["played"]
        timed = models is not None
        signature = json.dumps(dict(cfg, fix=None), sort_keys=True)
        key = (None if timed else signature, json.dumps(state, sort_keys=True), boost)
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
            if cfg["base"] == "ridge_rank":
                week = p4b_decision.ridge_rank(week, quote, prior, sprint)
                source = "ridge_rank"
        dev = p4b_decision.deviations(week, ref)
        report = engine.hybrid_report(week, state, prior, last, ref)
        plan = calendar(cfg, report, quote, prior, events, rnd, state, last, week, dev, (year, rnd))
        chip = plan["recommended"]
        if chip == "wildcard" and cfg["wc_value"]:
            # Build the wildcard squad from value-tilted points (Qwen4 opening formula), score as usual.
            tilted = deepcopy(week)
            for kind in ("drivers", "constructors"):
                values = p3_local.tilt({a["code"]: a["points"] for a in week[kind]},
                                       {a["code"]: a["price"] for a in week[kind]})
                for a in tilted[kind]:
                    a["points"] = values[a["code"]]
            alt = engine.hybrid_report(tilted, state, prior, last, ref)
            lineup = next(a["lineup"] for a in alt["alternatives"] if a["chip"] == "wildcard")
            report = deepcopy(report)
            for a in report["alternatives"]:
                if a["chip"] == "wildcard":
                    a["lineup"] = lineup
        team = report["baseline"] if not chip else next(
            a["lineup"] for a in report["alternatives"] if a["chip"] == chip)
        result = report, dict(plan=plan, lineup=team, source=source, projection=week)
        cache[key] = deepcopy(result)
        return result

    try:
        rows = engine.replay(year, archive=eb55.ADAPTIVE, planners=dict.fromkeys(ARMS), chooser=choose,
                             fix_threshold=threshold)
    finally:
        engine.d.after_qualifying = original
    return rows, fixlog


def strip(row):
    return {k: row[k] for k in ("year", "round", "start", "held_boost", "chip", "end", "net")}


def validate(rows):
    """local_yield must equal its Phase 4B path; rr must equal Phase 4B ridge_rank."""
    key = lambda r: (r["year"], r["round"])
    old = json.loads(P4B.read_bytes())["decisions"]
    for mine, theirs in (("local_yield", "local_yield"), ("rr", "ridge_rank")):
        a = sorted((r for r in rows if r["policy"] == mine), key=key)
        b = sorted((r for r in old if r["policy"] == theirs), key=key)
        if [strip(r) for r in a] != [strip(r) for r in b]:
            raise ValueError(f"{mine} drifted from Phase 4B {theirs}")


def run(output, workers, use_cache=True):
    pins = {robust_phase2.ARCHIVE: robust_phase2.PIN, challenge57.BASE: challenge57.PIN, **weight55.PINS}
    digest = engine.u.digest
    if any(digest(path) != value for path, value in pins.items()):
        raise ValueError("Input archive changed")
    modules = (p3_local, p4b_decision, challenge57, cc57_form, eb55, weight55, robust_phase2, audit57,
               engine, engine.u, engine.d, engine.h)
    files = [Path(__file__), P4B, *(Path(m.__file__) for m in modules)]
    hashes = {str(p): digest(p) for p in [*pins, *files]}
    output.mkdir(parents=True, exist_ok=False)
    metadata = dict(activated=False, cache=use_cache, arms=ARMS, wc_weeks=WC_WEEKS, discount=DISCOUNT,
                    sd_z=SD_Z, low_fix=LOW_FIX, shuffle=SHUFFLE, hashes=hashes)
    (output / "protocol.json").write_text(json.dumps(metadata, indent=2), encoding="utf8")
    with ProcessPoolExecutor(workers) as pool:
        parts = list(pool.map(season, YEARS, [use_cache] * 3))
    rows = [r for part, _ in parts for r in part]
    fixlog = [r for _, part in parts for r in part]
    validate(rows)
    if any(digest(Path(p)) != v for p, v in hashes.items()):
        raise ValueError("Inputs changed during replay")
    control = [r for r in json.loads(challenge57.BASE.read_bytes())["decisions"]
               if r["policy"] == challenge57.CONTROL]
    (output / "replay.json").write_text(json.dumps(dict(**metadata, decisions=control + rows),
                                                   allow_nan=False), encoding="utf8")
    (output / "fixlog.json").write_text(json.dumps(fixlog, indent=1), encoding="utf8")
    annual = audit57.compare(output / "results", [output])
    annual["vs_5711"] = annual[2026] - annual.at["local_yield", 2026]
    annual.to_csv(output / "leaderboard.csv")
    print(annual.to_string())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, choices=(1, 2, 3), default=3)
    parser.add_argument("--no-cache", action="store_true")
    args = parser.parse_args()
    run(args.output, args.workers, not args.no_cache)
