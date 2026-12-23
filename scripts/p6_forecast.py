"""Offline pre-lock form correction with shrinkage for infrequent race losses."""
from copy import deepcopy
from math import isfinite
from statistics import mean


def _history(week, prior):
    previous = None
    for field in prior:
        stamps = {(a["season"], a["round"]) for a in field.values()}
        if len(stamps) != 1:
            raise ValueError("Expected one historical weekend per field")
        current = stamps.pop()
        if previous and current <= previous:
            raise ValueError("History must be chronological")
        previous = current
    if not previous:
        return []
    year = week.get("season")
    if year is None:
        # A bare projection has no year. Require the immediately preceding round.
        if previous[1] != week["round"] - 1:
            raise ValueError("Supply season for an opening or non-contiguous forecast")
        year = previous[0]
    if previous >= (year, week["round"]):
        raise ValueError("History crosses lock")
    return [row for row in prior[-6:] if next(iter(row.values()))["season"] == year]


def _settled(a):
    return all(a.get(k) is not None and isfinite(a[k])
               for k in ("qualifying_points", "race_points", "actual_points"))


def adjust(week, prior, sprint):
    """Blend the base with recent qualifying and risk-adjusted ordinary race points.

    Negative race points proxy adverse results, including penalties. Pool their
    frequency and severity within each market. Keep the base sprint premium
    by blending the estimated regular weekend at the same 1.25 sprint scale.
    """
    result = deepcopy(week)
    recent = _history(week, prior)
    for market in ("drivers", "constructors"):
        pool = [a["race_points"] for row in recent for a in row.values()
                if a["asset_type"] == market[:-1] and _settled(a)]
        if not pool:
            continue
        losses = [p for p in pool if p < 0]
        loss_rate = len(losses) / len(pool)
        severity = mean(losses) if losses else 0.
        for asset in result[market]:
            code = asset["code"]
            history = [row[code] for row in recent if code in row and _settled(row[code])
                       and row[code]["asset_type"] == market[:-1]]
            normal = [a["race_points"] for a in history if a["race_points"] >= 0]
            if not normal:
                continue
            n = len(history)
            risk = (n - len(normal) + 6 * loss_rate) / (n + 6)
            race = (1 - risk) * mean(normal) + risk * severity
            pace = mean(a["qualifying_points"] for a in history[-3:])
            target = (pace + race) * (1.25 if sprint else 1.)
            asset["points"] += len(normal) / (len(normal) + 8) * (target - asset["points"])
    return result
