"""Season legality independent of the sale-price model in p4_price_audit."""
from datetime import datetime, timedelta
from math import isfinite

from scripts.audit_fantasy_2026 import CHIPS


def _fix_legal(fix, event, drivers, team, cash):
    times = {k: datetime.fromisoformat(v) for k, v in event["start_times"].items() if v}
    cutoff = times["race"] - timedelta(hours=1)
    if times["qualifying"] + timedelta(hours=2) > cutoff:
        return False
    if event["sprint"] and times["sprint"] + timedelta(hours=1) > cutoff:
        return False
    old, new = fix["outgoing"], fix["incoming"]
    if old not in team["drivers"] or new in team["drivers"] or new not in drivers:
        return False
    delta = round(drivers[new]["price"] - drivers[old]["price"], 6)
    boost = new if team["boost"] == old else team["boost"]
    return (fix["chip"] == "final_fix" and fix["boost"] == boost
            and delta <= cash and delta == round(fix["price_delta"], 6))


def validate(rows, raw):
    """Check one chronological replay. Pair with check_path for market prices and scoring."""
    season = raw["seasonResult"]
    events = {int(e["roundNumber"]): e for e in raw["races"]}
    size = len(events)
    if (len(rows) != size or len(raw["races"]) != size or set(events) != set(range(1, size+1))
            or len({r["policy"] for r in rows}) != 1):
        raise ValueError("Expected one complete season")
    expected = dict(current=[], free_transfers=2, used=[], bank=0., played=0, rounds_left=size)
    held_boost = None
    for n, row in enumerate(rows, 1):
        def require(ok, label):
            if not ok:
                raise ValueError(f"{row['policy']} R{n} failed {label}")

        event = events[n]
        require((row["year"], row["round"], row["event"]) ==
                (int(season["season"]), n, event["name"]), "calendar")
        require(row["start"] == expected and row["held_boost"] == held_boost, "carry")
        team, chip, fix = row["lineup"], row["chip"], row["fix"]
        plan = row["plan"]
        used = set(expected["used"])
        scheduled = [c for c in plan["chips"] if c is not None]
        require(len(plan["chips"]) == size-n+1 and len(scheduled) == len(set(scheduled))
                and set(scheduled) <= CHIPS-used, "chip calendar")
        require((fix is not None) == (chip == "final_fix") and
                team["chip"] == plan["recommended"] == (None if fix else chip), "chip selection")
        first = plan["chips"][0]
        require(plan["recommended"] == (None if first == "final_fix" else first), "calendar choice")
        if chip is not None:
            require(chip in CHIPS-used and (n > 1 or chip not in {"limitless", "wildcard", "final_fix"}),
                    "chip inventory")
            used.add(chip)

        result = season["raceResults"][str(n)]
        drivers = {a["abbreviation"]: a for a in result["drivers"] if a["isActive"]}
        teams = {a["abbreviation"] for a in result["constructors"]}
        ds, cs = team["drivers"], team["constructors"]
        roster = set(ds + cs)
        require(len(ds) == 5 and len(cs) == 2 and len(roster) == 7
                and set(ds) <= drivers.keys() and set(cs) <= teams, "roster")
        boost, triple = team["boost"], team["triple"]
        require(boost in ds and (triple in ds and triple != boost if chip == "triple_boost"
                                 else triple is None), "multipliers")

        held = set(expected["current"])
        incoming = roster-held if held else set()
        free = expected["free_transfers"]
        unlimited = chip in {"limitless", "wildcard"}
        fee = 0 if unlimited else -10 * max(0, len(incoming)-free)
        require(team["transfers"] == len(incoming) and sorted(team["transfers_in"]) == sorted(incoming)
                and sorted(team["transfers_out"]) == sorted(held-roster)
                and team["penalty"] == fee, "transfers")
        restore = chip == "limitless"
        cash = expected["bank"] if restore else round(team["budget"]-team["cost"], 6)
        carry = 2 + int(bool(held) and not unlimited and len(incoming) < free)
        require(team["restores"] == restore and isfinite(cash) and cash >= 0 and team["next_bank"] == cash
                and team["next_free"] == carry, "balances")
        if fix is not None:
            require(_fix_legal(fix, event, drivers, team, cash), "Final Fix")
        expected = dict(current=expected["current"] if restore else ds+cs, free_transfers=carry,
                        used=sorted(used), bank=cash, played=n, rounds_left=size-n)
        require(row["end"] == expected, "closing state")
        if not restore:
            held_boost = boost
