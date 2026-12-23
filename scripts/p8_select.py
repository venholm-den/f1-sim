"""Offline cross-season selector using only settled fallback forecast pairs."""
from math import fsum, isfinite
from statistics import mean

from scripts.p5_adaptive import SLOTS, _check_pair


def choose(year, rnd, history):
    """Use slot-weighted absolute errors, with pace as the cold start and tie break.

    Weight by reciprocal rank from the latest observation, halving the weight
    at each season boundary. Timed forecasts and openers are outside the sample.
    """
    previous = None
    advantages = []
    for season, number, pace, value, actual in history:
        stamp = season, number
        if number <= 1 or stamp >= (year, rnd) or (previous and stamp <= previous):
            raise ValueError("Expected chronological non-opening history before decision")
        previous = stamp
        _check_pair(pace, value)
        if pace["round"] != number or pace.get("season", season) != season:
            raise ValueError("Forecast origin does not match settlement")
        errors = []
        for market, slots in SLOTS.items():
            alternative = {a["code"]: a["points"] for a in value[market]}
            differences = []
            for asset in pace[market]:
                code = asset["code"]
                outcome = actual.get(code)
                if outcome is None or not isfinite(outcome):
                    raise ValueError("Missing or invalid settlement")
                differences.append(abs(asset["points"] - outcome) - abs(alternative[code] - outcome))
            errors.append(slots * mean(differences))
        advantages.append(fsum(errors) * .5 ** (year - season))

    score = fsum(gain / rank for rank, gain in enumerate(reversed(advantages), 1))
    return "local_yield_flex" if score > 0 else "pace_fixed"
