"""Offline Final Fix using qualifying classification as the starting-grid proxy."""
from collections import defaultdict
from datetime import timedelta
from functools import lru_cache
from math import isfinite, sqrt
from pathlib import Path
from statistics import mean

import numpy as np

from src.fantasy_chip_strategy import final_fix_strategy
from src.fantasy_market import instant, latest_tools_payload


def threshold(hurdle, rounds_left):
    """Release the five-point uncertainty reserve as future opportunities run out."""
    if hurdle is None:
        return None
    if rounds_left < 1:
        raise ValueError("Expected at least one round")
    return hurdle + 5 * sqrt((rounds_left - 1) / rounds_left)


@lru_cache(maxsize=4)
def _positions(year):
    """Only extract qualifying classifications. Grid penalties may change the start."""
    raw = latest_tools_payload(Path.cwd(), year)
    return {(int(n), str(a["id"])): a.get("qualifyingPosition")
            for n, race in raw["seasonResult"]["raceResults"].items() for a in race["drivers"]}


def _features(driver, history, size):
    q = driver["qualifying_points"]
    if q is None or not isfinite(q):
        return None
    place = _positions(driver["season"]).get((driver["round"], driver["asset_id"]))
    if place in ("NC", "NT", "DQ", "RT", "0"):
        position = size
    elif str(place).isdigit() and 1 <= int(place) <= size:
        position = int(place)
    else:
        return None
    price = driver["price"]
    past = history[driver["asset_id"]][-5:]
    pace = mean([.75 * price] + [a["race_points"] for a in past])
    typical_q = mean([price / 4] + [a["qualifying_points"] for a in past
                                    if a["qualifying_points"] is not None])
    return [price, position / size, q, pace, typical_q, q - price / 4]


def predict(drivers, prior):
    """Predict race-only Fantasy points using 24 earlier fields and rolling features."""
    if not drivers:
        return None
    origin = drivers[0]["season"], drivers[0]["round"]
    if any((a["season"], a["round"]) != origin for a in drivers):
        raise ValueError("Mixed current rounds")
    history = defaultdict(list)
    train, targets = [], []
    previous = None
    for i, field in enumerate(prior):
        stamps = {(a["season"], a["round"]) for a in field.values()}
        if len(stamps) != 1:
            raise ValueError("Mixed historical field")
        stamp = stamps.pop()
        if stamp >= origin or (previous and stamp <= previous):
            raise ValueError("Expected chronological history strictly before qualifying")
        previous = stamp
        pool = [a for a in field.values() if a["asset_type"] == "driver"
                and a["race_points"] is not None and isfinite(a["race_points"])]
        if i >= len(prior) - 24:
            for a in pool:
                features = _features(a, history, len(pool))
                if features is not None:
                    train.append(features)
                    targets.append(a["race_points"])
        for a in pool:
            history[a["asset_id"]].append(a)
    current = [_features(a, history, len(drivers)) for a in drivers]
    if None in current or len(train) < len(drivers):
        return None
    x = np.asarray(train)
    center = x.mean(axis=0)
    scale = x.std(axis=0)
    scale[scale == 0] = 1
    z = (x - center) / scale
    intercept = mean(targets)
    # Regularise by one grid of observations, matching the pre-lock ridge prior.
    coef = np.linalg.solve(z.T @ z + len(drivers) * np.eye(z.shape[1]),
                           z.T @ (np.asarray(targets) - intercept))
    values = intercept + ((np.asarray(current) - center) / scale) @ coef
    return {a["code"]: float(v) for a, v in zip(drivers, values, strict=True)}


def after_qualifying(report, event, field, prior, last):
    times = event["start_times"]
    qualifying = instant(times.get("qualifying"))
    race = instant(times.get("race"))
    sprint = instant(times.get("sprint"))
    if not qualifying or not race:
        return None
    end = qualifying + timedelta(hours=2)
    cutoff = race - timedelta(hours=1)
    if end > cutoff or (event["sprint"] and (not sprint or sprint + timedelta(hours=1) > cutoff)):
        return None
    remaining = predict([a for a in field if a["asset_type"] == "driver"], prior)
    if remaining is None or set(remaining) != set(report["driver_codes"]):
        return None
    return final_fix_strategy(report, last, remaining, qualifying_end=end,
                              forecast_at=cutoff, as_of=cutoff, race_start=race)
