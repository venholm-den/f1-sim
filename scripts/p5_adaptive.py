"""Choose a fallback ordering per market from completed same-season weekends.

The caller resets history at season start because replay weeks omit the year.
"""
from copy import deepcopy
from itertools import combinations
from math import isfinite

POLICIES = ("adaptive_rank", "adaptive_value")
SLOTS = {"drivers": 5, "constructors": 2}


def _check_pair(form, ridge):
    for key in ("event", "round", "season"):
        if form.get(key) != ridge.get(key):
            raise ValueError("Forecast origin differs")
    for market in SLOTS:
        fields = []
        for week in (form, ridge):
            assets = week[market]
            prices = {a["code"]: a["price"] for a in assets}
            if not assets or len(prices) != len(assets):
                raise ValueError("Empty or duplicate market")
            if any(not isfinite(a["points"]) or not isfinite(a["price"]) or a["price"] <= 0
                   for a in assets):
                raise ValueError("Invalid market projection")
            fields.append(prices)
        if fields[0] != fields[1]:
            raise ValueError("Asset identities or prices differ")


def _score(policy, assets, actual, slots):
    if policy == "adaptive_value":
        # A selection proxy only. The normal optimiser still enforces the budget.
        ranked = sorted(assets, key=lambda a: (-a["points"] / a["price"], a["code"]))
        return sum(actual[a["code"]] for a in ranked[:slots])

    # Signed concordance gives zero credit for a predicted tie. Normalise by
    # comparable pairs so a weekend with more active drivers cannot dominate.
    concordance = count = 0
    for left, right in combinations(assets, 2):
        gap = actual[left["code"]] - actual[right["code"]]
        if gap:
            product = gap * (left["points"] - right["points"])
            concordance += int(product > 0) - int(product < 0)
            count += 1
    return concordance / count if count else 0.


def select(policy, form, ridge, history):
    """Return a fresh week using ridge for markets where it beat form to date."""
    if policy not in POLICIES:
        raise ValueError("Unknown adaptive policy")
    _check_pair(form, ridge)
    advantage = dict.fromkeys(SLOTS, 0.)
    previous = 0
    for baseline, challenger, actual in history:
        _check_pair(baseline, challenger)
        if (baseline.get("season") != form.get("season")
                or not previous < baseline["round"] < form["round"]):
            raise ValueError("Expected chronological same-season history strictly before the decision")
        previous = baseline["round"]
        for market, slots in SLOTS.items():
            if any(a["code"] not in actual or not isfinite(actual[a["code"]]) for a in baseline[market]):
                raise ValueError("Missing or invalid settlement")
            gain = _score(policy, challenger[market], actual, slots)
            advantage[market] += gain - _score(policy, baseline[market], actual, slots)

    result = deepcopy(form)
    for market, delta in advantage.items():
        if delta > 0:
            result[market] = deepcopy(ridge[market])
    return result
