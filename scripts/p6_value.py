"""Offline purchasing-power utility. Never use adjusted points to measure prediction error."""
from collections import defaultdict
from copy import deepcopy
from math import isfinite
from statistics import mean


def _yield(points, price, sprint):
    return max(-2., min(4., points / price / (1.25 if sprint else 1.)))


def adjust(week, prior, sprint, left):
    """Price a projected revaluation over at most four subsequent weekends.

    Learn the relationship between rolling points per million and price changes
    within this season and market. Shrink sparse neighbourhoods toward zero.
    A marginal million is assumed to buy one point per weekend, discounted 20%.
    """
    result = deepcopy(week)
    if left < 1:
        raise ValueError("Expected at least one round")
    if left == 1 or week["round"] == 1 or not prior:
        return result
    season = week.get("season", next(iter(prior[-1].values()))["season"])
    recent = defaultdict(list)
    samples = defaultdict(list)
    last = None
    for field in prior:
        stamp, = {(a["season"], a["round"]) for a in field.values()}
        if stamp >= (season, week["round"]) or (last and stamp <= last):
            raise ValueError("Expected chronological settlements before this round")
        last = stamp
        if stamp[0] != season:
            continue
        for code, a in field.items():
            points, price, move = a["actual_points"], a["price"], a["price_change"]
            if points is None or price <= 0 or not all(map(isfinite, (points, price))):
                continue
            recent[code].append(_yield(points, price, a["sprint_points"] is not None))
            if move is not None and isfinite(move):
                samples[a["asset_type"]].append((mean(recent[code][-3:]), price, move))

    horizon = sum(.8 ** i for i in range(min(4, left - 1)))
    for market in ("driver", "constructor"):
        for asset in result[market + "s"]:
            price = asset["price"]
            forecast = _yield(asset["points"], price, sprint)
            target = mean(recent[asset["code"]][-2:] + [forecast])
            weight, change = 5., 0.
            for value, cost, move in samples[market]:
                similarity = 1 / (1 + ((value - target) / .5)**2 + ((cost - price) / 5)**2)
                weight += similarity
                change += similarity * move
            asset["points"] += horizon * change / weight
    return result
