"""Check each valuation replay against the raw season captures and project scoring."""
import argparse
import csv
import json
from pathlib import Path

from scripts import audit57, p4_valuation


def check_path(rows, raw, mode):
    previous = {}
    bank = 0
    held = set()
    transfers = 2
    for number, row in enumerate(rows, 1):
        event = raw["seasonResult"]["raceResults"][str(number)]
        drivers = {a["abbreviation"]: a for a in event["drivers"] if a["isActive"]}
        constructors = {a["abbreviation"]: a for a in event["constructors"]}
        pool = {**drivers, **constructors}
        prices = {c: a["price"] for c, a in pool.items()}
        for code in held - pool.keys():
            asset, = [a for a in event["drivers"] if a["abbreviation"] == code]
            old = previous[code]
            prices[code] = {"archive": asset["price"], "original": old["price"],
                            "continuity": round(old["price"] + old["priceChange"], 1)}[mode]
        pick = row["lineup"]
        chip = row["chip"]
        team = set(pick["drivers"] + pick["constructors"])
        if len(team & drivers.keys()) != 5 or len(team & constructors.keys()) != 2 or len(team) != 7:
            raise ValueError("Invalid lineup")
        budget = round(bank + sum(prices[c] for c in held), 6) if held else 100
        cost = round(sum(prices[c] for c in team), 6)
        unlimited = chip in ("limitless", "wildcard")
        moves = len(team - held) if held else 0
        penalty = 0 if unlimited else -10 * max(0, moves - transfers)
        transfers = 2 + int(bool(held) and not unlimited and moves < transfers)
        if chip != "limitless":
            bank = round(budget - cost, 6)
            held = team
        if (budget != pick["budget"] or cost != pick["cost"] or bank < 0 or bank != row["end"]["bank"]
                or held != set(row["end"]["current"]) or transfers != row["end"]["free_transfers"]
                or penalty != pick["penalty"]):
            raise ValueError(f"Funding drift at {row['year']} {row['policy']} R{number}")
        key = "nnPoints" if chip == "no_negative" else "points"
        points = {c: sum(s["totalPoints"][key] for s in pool[c]["raceResult"].values()) for c in team}
        boost = pick["boost"]
        bonus = max(points[c] for c in pick["drivers"]) if chip == "autopilot" else points[boost]
        if chip == "triple_boost":
            if pick["triple"] == boost:
                raise ValueError("Boosted drivers must differ")
            bonus += 2 * points[pick["triple"]]
        fix = row["fix"]
        delta = 0
        if fix:
            old, new = fix["outgoing"], fix["incoming"]
            if prices[new] - prices[old] > bank + 1e-6:
                raise ValueError("Unaffordable Final Fix")
            delta = (2 if old == boost else 1) * sum(
                sign * drivers[c]["raceResult"]["R"]["totalPoints"]["points"]
                for sign, c in ((1, new), (-1, old)))
        score = sum(points.values()) + bonus + penalty + delta
        if score != row["net"]:
            raise ValueError("Independent score differs")
        yield dict(policy=row["policy"], year=row["year"], round=number, budget=budget, cost=cost,
                   bank=bank, fee=penalty, bonus=bonus, fix=delta, net=score)
        # Limitless can restore a driver who remains inactive next round.
        previous.update(pool)


def verify(folder):
    replay = json.loads((folder / "replay.json").read_bytes())
    if replay["activated"] or any(p4_valuation.engine.u.digest(Path(p)) != v for p, v in replay["hashes"].items()):
        raise ValueError("Replay inputs changed")
    rows = replay["decisions"]
    ledger = []
    _, sources = p4_valuation.engine.u.archive(p4_valuation.eb55.ADAPTIVE)
    for year in (2024, 2025, 2026):
        raw, _, source = p4_valuation.engine.d.read_market(Path.cwd(), year)
        if sources[str(year)] != source:
            raise ValueError("Market drift")
        control = [r for r in rows if r["year"] == year and r["policy"] == "original_local_yield"]
        if [r["round"] for r in control] != list(range(1, len(raw["races"]) + 1)):
            raise ValueError("Incomplete control")
        for mode in p4_valuation.SCENARIOS:
            for policy in p4_valuation.POLICIES:
                path = [r for r in rows if r["year"] == year and r["policy"] == f"{mode}_{policy}"]
                audit57.validate(path, control)
                ledger.extend(check_path(path, raw, mode))
    if len(ledger) != len(rows):
        raise ValueError("Unexpected policy rows")
    with (folder / "audit.csv").open("x", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, fieldnames=ledger[0])
        writer.writeheader()
        writer.writerows(ledger)
    print(f"Checked {len(ledger)} decisions")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    verify(parser.parse_args().folder)
