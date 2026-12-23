"""Sensitivity of recorded purchases to inactive-driver sale prices, without replanning."""
from pathlib import Path

import pandas as pd

from scripts import phase7


def first_shortfall(path, raw, scenario):
    bank, previous = 0., {}
    changed = []
    for r in path:
        n = r["round"]
        event = raw["seasonResult"]["raceResults"][str(n)]
        listed = event["drivers"] + event["constructors"]
        active = {a["abbreviation"]:a for a in listed if a.get("isActive", True)}
        budget = bank if n > 1 else 100.
        for code in r["start"]["current"]:
            if code in active:
                budget += active[code]["price"]
                continue
            original = previous[code]
            replacement, = [a for a in listed if a["abbreviation"] == code]
            value = replacement["price"] if scenario == "archive" else round(
                original["price"] + original["priceChange"], 1)
            if value != original["price"]:
                changed.append(f"R{n} {code}")
            budget += value
        previous = active
        if r["chip"] == "limitless":
            continue
        bank = round(budget - r["lineup"]["cost"], 6)
        needed = max(0, r["fix"]["price_delta"]) if r["fix"] else 0
        if bank + 1e-6 < needed:
            return n, round(needed-bank, 6), ", ".join(changed)
    return 0, 0., ", ".join(changed)


def stress(replay):
    diagnostics = []
    for year in (2024,2025,2026):
        raw, _, _ = phase7.engine.d.read_market(Path.cwd(), year)
        for policy in replay["arms"]:
            path = [r for r in replay["decisions"] if r["year"] == year and r["policy"] == policy]
            for mode in ("archive", "continuity"):
                rnd, gap, changes = first_shortfall(path, raw, mode)
                diagnostics.append(dict(policy=policy,year=year,scenario=mode,
                                        first_shortfall=rnd,shortfall=gap,repriced=changes))
    return pd.DataFrame(diagnostics)
