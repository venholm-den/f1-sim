"""Opening draft adjustments for pre-lock eb_plain projections only."""
from collections import defaultdict
from copy import deepcopy
from itertools import pairwise
from math import isfinite, log2
from statistics import median

POLICIES = ("draft_team", "draft_flex")


def _team(week, quote):
    """Cross-check team point shares in the two markets, keeping their totals."""
    drivers = {a["code"]: a for a in week["drivers"]}
    constructors = {a["code"]: a for a in week["constructors"]}
    pairs = defaultdict(list)
    for row in quote:
        if row["asset_type"] != "driver":
            continue
        # The archived provider identifies a seat as CONSTRUCTOR_DRIVER.
        team, _, seat = row["asset_id"].partition("_")
        if seat != row["code"] or team not in constructors:
            raise ValueError("Ambiguous driver to constructor mapping")
        pairs[team].append(drivers[seat])
    if any(len(pairs[c]) != 2 for c in constructors):
        raise ValueError("Expected two drivers per constructor")
    driver_total = sum(row["points"] for row in drivers.values())
    constructor_total = sum(row["points"] for row in constructors.values())
    if min(driver_total, constructor_total) <= 0:
        raise ValueError("Expected positive opening market totals")
    ratio = driver_total / constructor_total
    for code, constructor in constructors.items():
        seats = pairs[code]
        cost = sum(d["price"] for d in seats)
        implied_constructor = sum(d["points"] for d in seats) / ratio
        implied_drivers = constructor["points"] * ratio
        for d in seats:
            # Split the independent constructor estimate using current price shares.
            d["points"] = (d["points"] + implied_drivers * d["price"] / cost) / 2
        constructor["points"] = (constructor["points"] + implied_constructor) / 2


def _flex(assets):
    """Prefer nearby affordable swaps, a proxy for flexibility before the draft."""
    prices = sorted(a["price"] for a in assets)
    if len(prices) < 2:
        return
    width = 2 * median(b - a for a, b in pairwise(prices))
    for asset in assets:
        # Includes self as the hold option. A doubling earns half a utility point.
        options = sum(asset["price"] - width <= p <= asset["price"] for p in prices)
        asset["points"] += 0.5 * log2(options)


def project(policy, week, quote, prior, sprint):
    """Return a draft utility copy. The supplied EB means already reflect history and sprint."""
    if policy not in POLICIES:
        raise ValueError("Unknown draft policy")
    if not quote or any((q["season"], q["round"]) != (quote[0]["season"], 1) for q in quote):
        raise ValueError("Opening quote required")
    result = deepcopy(week)
    for kind in ("driver", "constructor"):
        assets = result[kind + "s"]
        listed = [q for q in quote if q["asset_type"] == kind]
        prices = {q["code"]: q["price"] for q in listed}
        if (not prices or len(prices) != len(listed) or len(prices) != len(assets)
                or {a["code"]: a["price"] for a in assets} != prices
                or any(not isfinite(p) or p <= 0 for p in prices.values())
                or any(not isfinite(a["points"]) for a in assets)):
            raise ValueError("Draft field differs from opening market or has invalid values")
        if policy == "draft_flex":
            _flex(assets)
    if policy == "draft_team":
        _team(result, quote)
    return result
