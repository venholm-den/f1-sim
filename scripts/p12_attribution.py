"""One-week counterfactuals. Never carry the challenger into the next round."""
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from scripts import phase9 as p, p11_fantasy, p4_price_audit

OUT = Path("outputs/phase12/attribution")
REF = Path("outputs/phase11/r1/replay.json")
PIN = "1ce64fa344f5e0c974ab1edaf089795accf286cb2bc8f538f3524f48e0b636d8"
PARTS = ["roster", "boost", "fee", "chip", "fix"]


def components(lineup, actual, ordinary, net, fix):
    """Start at the no-chip plan. Charge all induced roster/fee changes to chips."""
    roster = sum(actual[c] for c in lineup["drivers"] + lineup["constructors"])
    boost, fee = actual[lineup["boost"]], lineup["penalty"]
    if roster + boost + fee != ordinary:
        raise ValueError("Ordinary score mismatch")
    return dict(roster=roster, boost=boost, fee=fee, chip=net - ordinary - fix, fix=fix)


def compare(left, right):
    if any(left[k] != right[k] for k in ("year", "round", "start", "held_boost")):
        raise ValueError("Different starting resources")
    delta = {k: right["parts"][k] - left["parts"][k] for k in PARTS}
    if sum(delta.values()) != right["net"] - left["net"]:
        raise ValueError("Attribution drift")
    return dict(year=left["year"], round=left["round"], event=left["event"],
                recent=left["net"], combined=right["net"], delta=sum(delta.values()),
                recent_chip=left["chip"], combined_chip=right["chip"],
                actual_fee_change=right["lineup"]["penalty"] - left["lineup"]["penalty"], **delta)


def replay(year, *, archive, planners, chooser, fix_threshold):
    engine = p.engine
    evidence, sources = engine.u.archive(archive)
    data, market, source = engine.d.read_market(Path.cwd(), year)
    earlier, previous, before = engine.d.read_market(Path.cwd(), year - 1)
    if sources[str(year)] != source or sources[str(year - 1)] != before:
        raise ValueError("Market drift")
    prior = [engine.d.outcomes(earlier, n, engine.d.active(previous[n])) for n in sorted(previous)]
    rules = engine.u.fantasy_scoring_for_season(year)["team"]
    events = {int(e["roundNumber"]): e for e in data["races"]}
    state = dict(current=[], bank=0., free_transfers=2, played=0, rounds_left=len(events), used=[])
    boost, rows, last, control = None, [], {}, []
    for rnd, event in sorted(events.items()):
        field = engine.d.active(market[rnd])
        quote = [{k: a[k] for k in ("season", "round", "asset_id", "asset_type", "code", "price")} for a in field]
        item = evidence.get((year, rnd))
        reference = models = None
        if item and item["timing"] == "timed":
            calendar = [{k: events[n][k] for k in ("name", "sprint")}
                        for n in range(rnd, min(rnd + 3, len(events) + 1))]
            plans = engine.u.estimates(quote, [a for r in prior for a in r.values()], calendar, item, arms=engine.u.ARMS)
            reference = engine.u.form(quote, prior, calendar[0])
            models = dict(equal=plans["direct"], direct=plans["control"], form=[reference[0], *plans["direct"][1:]])
        decisions = {name: chooser(name, deepcopy(state), boost, quote, prior, events, rnd, last,
                                    models, reference, rules, planner=None) for name in planners}
        last.update({a["code"]: a["price"] for a in quote})
        for name, (report, row) in decisions.items():
            if row["reserve"] != 0:
                raise ValueError("Cannot carry a separate reserve")
            row["fix"] = None
            hurdle = fix_threshold(name, row["plan"]["post_q_hurdle"], state["rounds_left"])
            if hurdle is not None:
                fix = engine.d.after_qualifying(dict(report, rounds_left=1), event, field, prior, last)
                if fix and fix["expected_gain_remaining"] > hurdle:
                    row["fix"] = dict(fix, reserve=hurdle)
        result = engine.d.outcomes(data, rnd, field)
        actual = {c: a["actual_points"] for c, a in result.items()}
        protected = {c: actual[c] + a["protection"] for c, a in result.items()}
        race = {c: a["race_points"] for c, a in result.items()}
        for name, (report, row) in decisions.items():
            score = engine.d.settle(report, row["plan"]["recommended"], actual, no_negative=protected,
                                    fix=row["fix"], remaining_actual=race)
            trial = dict(year=year, round=rnd, event=event["name"], policy=name, start=state,
                         held_boost=boost, chip=score["chip"], end=score["next_week"], net=score["net"], **row)
            verified = list(p4_price_audit.check_path(control + [trial], data, "original"))[-1]
            ordinary = engine.d.settle(report, None, actual)["net"]
            trial["parts"] = components(report["baseline"], actual, ordinary, score["net"], verified["fix"])
            trial["ordinary"] = report["baseline"]
            rows.append(trial)
        anchor = next(r for r in rows[-2:] if r["policy"] == "original__recent")
        control.append(anchor)
        state = anchor["end"]
        if anchor["chip"] != "limitless":
            boost = anchor["lineup"]["boost"]
        prior.append(result)
        print(year, rnd, flush=True)
    return rows


def season(year):
    policies = {key: p11_fantasy.POLICIES[key] for key in ("recent", "combined")}
    with patch.object(p, "MODES", ("original",)), patch.object(p.engine, "replay", replay):
        return p.season(year, policies=policies, adjust=p11_fantasy.adjust)


def run():
    if p.engine.u.digest(REF) != PIN:
        raise ValueError("Phase 11 reference drift")
    expected = {(r["year"], r["round"]): r for r in json.loads(REF.read_bytes())["decisions"]
                if r["policy"] == "original__recent"}
    with ProcessPoolExecutor(3) as pool:
        rows = [r for block in pool.map(season, [2024, 2025, 2026]) for r in block]
    records = []
    for left, right in zip(rows[::2], rows[1::2], strict=True):
        ref = expected[left["year"], left["round"]]
        if any(left[k] != ref[k] for k in ("policy", "start", "held_boost", "lineup", "chip", "fix", "net", "end")):
            raise ValueError("Control drift")
        records.append(compare(left, right))
    frame = pd.DataFrame(records)
    if frame.groupby("year").size().to_dict() != {2024: 24, 2025: 24, 2026: 23}:
        raise ValueError("Missing events")
    OUT.mkdir(exist_ok=True, parents=True)
    frame.to_csv(OUT / "events.csv", index=False)
    (OUT / "decisions.json").write_text(json.dumps(rows, allow_nan=False), encoding="utf8")
    summary = frame.groupby("year")[["recent", "combined", "delta", *PARTS, "actual_fee_change"]].sum()
    summary.to_csv(OUT / "summary.csv")
    print(summary.to_string())


if __name__ == "__main__":
    run()
