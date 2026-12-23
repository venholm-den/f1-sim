"""Offline selector for settled same-season fallback forecasts."""
from math import fsum, isfinite
from statistics import mean, median

from scripts.p5_adaptive import SLOTS, _check_pair


def choose(year, rnd, history):
    """Use pace only with a positive median advantage over recent weekends.

    Require three paired observations in the previous five calendar rounds.
    Missing forecasts do not count. The median limits the influence of a
    single shock. Weight market errors by the number of roster slots.
    """
    previous = None
    gains = []
    for season, number, pace, value, actual in history:
        stamp = season, number
        if number <= 1 or stamp >= (year, rnd) or (previous and stamp <= previous):
            raise ValueError("Expected chronological non-opening history before decision")
        previous = stamp
        _check_pair(pace, value)
        if pace["round"] != number or pace.get("season", season) != season:
            raise ValueError("Forecast origin does not match settlement")
        if season != year or number < rnd - 5:
            continue
        markets = []
        for market, slots in SLOTS.items():
            alternative = {a["code"]: a["points"] for a in value[market]}
            differences = []
            for asset in pace[market]:
                code = asset["code"]
                outcome = actual.get(code)
                if outcome is None or not isfinite(outcome):
                    raise ValueError("Missing or invalid settlement")
                differences.append(abs(alternative[code] - outcome) - abs(asset["points"] - outcome))
            markets.append(slots * mean(differences))
        gains.append(fsum(markets))
    return "pace_fixed" if len(gains) >= 3 and median(gains) > 0 else "local_yield_flex"
