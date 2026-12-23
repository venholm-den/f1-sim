"""Replan both 2026 paths under Phase 4 inactive sale price scenarios."""
import json
from pathlib import Path

import pandas as pd

from scripts import challenge57, eb55, weight55, phase6, phase5_report, p4_price_audit
from scripts.p4_valuation import sale_prices, SCENARIOS

engine = phase6.engine
BASE = Path("outputs/phase7/r1/replay.json")
POLICIES = ("pace_fixed", "ridge_rank_pace")


def season(year):
    data, market, source = engine.d.read_market(Path.cwd(), year)
    frozen = json.loads(BASE.read_bytes())
    expected = {(r["policy"], r["round"]): r for r in frozen["decisions"]
                if r["year"] == year and r["policy"] in POLICIES}
    weights = weight55.train()
    arms = {f"{mode}_{policy}": (mode, policy) for mode in SCENARIOS for policy in POLICIES}
    cache = {}

    def choose(name, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner):
        mode, policy = arms[name]
        prices = sale_prices(market[rnd], prior, last, state["current"], mode)
        key = (rnd, policy, json.dumps(state, sort_keys=True), boost, tuple(sorted(prices.items())))
        if key not in cache:
            if models is not None:
                result = engine.choose("opening_3", state, boost, quote, prior, events, rnd, prices,
                                       challenge57.joint(models, weights, year, rnd), reference, rules)
            else:
                row = expected[policy, rnd]
                week = row["projection"]
                utility = phase6.flex(week,state["rounds_left"]) if rnd>1 and policy=="pace_fixed" else week
                ref = engine.d.estimates(quote, prior, events[rnd])
                report = engine.hybrid_report(utility, state, prior, prices, ref)
                plan = engine.d.calendar(report, quote, prior, events, rnd, state, prices)
                chip = plan["recommended"]
                team = report["baseline"] if not chip else next(
                    a["lineup"] for a in report["alternatives"] if a["chip"] == chip)
                result = report, dict(plan=plan, lineup=team, source=row["source"], projection=week)
            cache[key] = result
        report, decision = cache[key]
        return report, dict(decision)

    rows = engine.replay(year, archive=eb55.ADAPTIVE, planners=dict.fromkeys(arms), chooser=choose,
                         fix_threshold=lambda p, h, n: None if h is None else eb55.threshold("fix_buffer", h, n))
    for row in rows:
        mode, policy = arms[row["policy"]]
        if mode == "original" and dict(row, policy=policy) != expected[policy, row["round"]]:
            raise ValueError(f"Original path drift {year} {policy} {row['round']}")
    return rows


if __name__ == "__main__":
    phase5_report.check(BASE.parent)
    raw, _, _ = engine.d.read_market(Path.cwd(), 2026)
    rows = season(2026)
    ledger = []
    for mode in SCENARIOS:
        for policy in POLICIES:
            path = [r for r in rows if r["policy"] == f"{mode}_{policy}"]
            if len(path) != 23:
                raise ValueError("Incomplete path")
            ledger.extend(p4_price_audit.check_path(path,raw,mode))
    frame = pd.DataFrame(ledger)
    frame.to_csv(BASE.parent / "replanned.csv", index=False)
    print(frame.groupby("policy").net.sum())
