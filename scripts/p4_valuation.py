"""Replay two frozen Phase 4B prediction paths under alternative sale prices."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

from scripts import audit57, challenge57, eb55, weight55
from scripts.audit_fantasy_2026 import audit

engine = challenge57.engine
BASE = Path("outputs/phase4-final/rerun-4b/replay.json")
POLICIES = ("local_yield", "ridge_rank")
SCENARIOS = ("original", "archive", "continuity")


def sale_prices(rows, prior, last, held, mode):
    """Use the active seat if present. A duplicate inactive seat is ambiguous."""
    if mode == "original":
        return last
    active = {a["code"] for a in engine.d.active(rows)}
    prices = last.copy()
    for code in set(held) - active:
        inactive = [a for a in rows if a["code"] == code]
        if len(inactive) != 1:
            raise ValueError(f"Ambiguous inactive price for {code}")
        asset = inactive[0]
        price = asset["price"]
        if mode == "continuity":
            previous = prior[-1][code]
            if previous["asset_id"] != asset["asset_id"]:
                raise ValueError("Seat changed")
            price = round(previous["price"] + previous["price_change"], 1)
        prices[code] = price
    return prices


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
                ref = engine.d.estimates(quote, prior, events[rnd])
                report = engine.hybrid_report(week, state, prior, prices, ref)
                plan = engine.d.calendar(report, quote, prior, events, rnd, state, prices)
                chip = plan["recommended"]
                team = report["baseline"] if not chip else next(
                    a["lineup"] for a in report["alternatives"] if a["chip"] == chip)
                result = report, dict(plan=plan, lineup=team, source=row["source"], projection=week)
            cache[key] = result
        report, decision = cache[key]
        return report, dict(decision)

    rows = engine.replay(year, archive=eb55.ADAPTIVE, planners=dict.fromkeys(arms), chooser=choose,
                         fix_threshold=lambda p, h, n: eb55.threshold("fix_buffer", h, n))
    for row in rows:
        mode, policy = arms[row["policy"]]
        if mode == "original" and dict(row, policy=policy) != expected[policy, row["round"]]:
            raise ValueError(f"Original path drift {year} {policy} {row['round']}")
    return rows


def run(output):
    import pandas as pd
    output.mkdir(parents=True, exist_ok=False)
    hashes = {str(p): engine.u.digest(p) for p in (BASE, Path(__file__), *weight55.PINS)}
    if any(hashes[str(p)] != h for p, h in weight55.PINS.items()):
        raise ValueError("Inputs changed")
    with ProcessPoolExecutor(3) as pool:
        rows = [r for part in pool.map(season, (2024, 2025, 2026)) for r in part]
    if any(engine.u.digest(Path(p)) != value for p, value in hashes.items()):
        raise ValueError("Inputs changed during replay")
    control = [r for r in rows if r["policy"] == "original_local_yield"]
    for name in sorted({r["policy"] for r in rows}):
        path = [r for r in rows if r["policy"] == name]
        audit57.validate(path, control)
        if name.startswith("original_"):
            audit([r for r in path if r["year"] == 2026])
    (output / "replay.json").write_text(json.dumps(dict(activated=False, hashes=hashes, decisions=rows),
                                                   allow_nan=False), encoding="utf8")
    annual = pd.DataFrame(rows).groupby(["policy","year"]).net.sum().unstack()
    annual.to_csv(output / "annual.csv")
    print(annual)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output)
