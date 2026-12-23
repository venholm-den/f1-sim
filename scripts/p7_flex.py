"""Offline roster utility for the Phase 7 adaptive cash reserve experiment."""
from copy import deepcopy
from math import isfinite
from statistics import mean


def adjust(week, state, prior, sprint):
    """Discount spend when banked cash cannot absorb recent transfer price moves.

    The reserve covers two sides of a typical swap. An extra free transfer
    makes it easier to raise cash. Inherit Phase 6's four-week ceiling; the
    input forecast already accounts for sprint points. Keep raw forecasts
    separate from these solver utilities.
    """
    result = deepcopy(week)
    left, bank, free = state["rounds_left"], state["bank"], state["free_transfers"]
    if left < 1 or not isfinite(bank) or bank < 0 or free < 0:
        raise ValueError("Invalid roster state")
    moves = []
    previous = None
    for field in prior:
        stamp, = {(a["season"], a["round"]) for a in field.values()}
        if stamp >= (week["season"], week["round"]) or (previous and stamp <= previous):
            raise ValueError("Expected chronological settlements before this round")
        previous = stamp
        if stamp[0] == week["season"]:
            moves.extend(abs(a["price_change"]) for a in field.values()
                         if a["price_change"] is not None and isfinite(a["price_change"]))
    if left == 1 or not moves:
        return result
    reserve = 2 * mean(moves)
    if not reserve or bank >= reserve:
        return result
    pressure = (1 - bank / reserve) * 2 / max(2, free)
    charge = .1 * min(4, left - 1) * pressure
    for asset in result["drivers"] + result["constructors"]:
        asset["points"] -= charge * asset["price"]
    return result
