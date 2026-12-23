"""Offline corrections to form_own, using only earlier same-season outcomes."""
from collections import defaultdict
from statistics import mean

import numpy as np

POLICIES = ("pred_recovery", "pred_ridge")


def _history(quote, prior):
    year, rnd = quote[0]["season"], quote[0]["round"]
    if any((a["season"], a["round"]) != (year, rnd) for a in quote):
        raise ValueError("Mixed quote rounds")
    fields = []
    for field in prior:
        stamps = {(r["season"], r["round"]) for r in field.values()}
        if not stamps:
            continue
        stamp = min(stamps)
        if len(stamps) != 1 or stamp >= (year, rnd):
            raise ValueError("Mixed history or history crosses lock")
        if stamp[0] == year:
            if fields and fields[-1][0] >= stamp[1]:
                raise ValueError("Expected distinct chronological rounds")
            fields.append((stamp[1], list(field.values())))
    return fields


def _recovery(pool, fields, rnd):
    # The baseline averages the last three weekends with at least one price prior.
    # Pool half the negative race component by asset type, conserving its total.
    correction = defaultdict(float)
    for n, rows in fields:
        if n < rnd - 3:
            continue
        downside = {r["asset_id"]: max(0., -r["race_points"]) for r in rows
                    if r["race_points"] is not None}
        if downside:
            typical = mean(downside.values())
            for key, loss in downside.items():
                correction[key] += .5 * (loss - typical)
    return {a["code"]: correction[a["asset_id"]] / (1 + min(3, rnd - 1)) for a in pool}


def _standard(row):
    return row["actual_points"] - (row["sprint_points"] or 0.)


def _features(asset, previous):
    price = asset["price"]
    recent = previous[asset["asset_id"]][-3:]
    # Keep missing outcomes distinct from actual scores of zero.
    form = mean([price] + [_standard(r) for r in recent])
    qualifying = mean([0.] + [r["qualifying_points"] for r in recent
                             if r["qualifying_points"] is not None])
    return [price, form, qualifying]


def _ridge(pool, fields, points, sprint):
    previous = defaultdict(list)
    train, targets = [], []
    for _, rows in fields:
        # Materialise all features before any outcomes from this round are visible.
        if previous:
            for row in rows:
                if row["actual_points"] is not None:
                    train.append(_features(row, previous))
                    targets.append(_standard(row))
        for row in rows:
            if row["actual_points"] is not None:
                previous[row["asset_id"]].append(row)
    if not train:
        return {}
    x = np.asarray(train, dtype=float)
    center, scale = x.mean(axis=0), x.std(axis=0)
    scale[scale == 0] = 1.
    z = (x - center) / scale
    intercept = mean(targets)
    # One grid of pseudo-observations stabilises the early-season regression.
    beta = np.linalg.solve(z.T @ z + len(pool) * np.eye(z.shape[1]),
                           z.T @ (np.asarray(targets) - intercept))
    corrections = {}
    for asset in pool:
        code = asset["code"]
        history = previous[asset["asset_id"]]
        features = (_features(asset, previous) - center) / scale
        predicted = float(intercept + features @ beta)
        if sprint:
            bonuses = [r["sprint_points"] for r in history if r["sprint_points"] is not None]
            predicted += mean([asset["price"] / 4] + bonuses[-3:])
        corrections[code] = .5 * (predicted - points[code])
    return corrections


def project(policy, week, quote, prior, sprint):
    """Return new rows and preserve all non-point fields."""
    if policy not in POLICIES:
        raise ValueError("Unknown projection policy")
    fields = _history(quote, prior)
    result = dict(week)
    for kind in ("driver", "constructor"):
        pool = [a for a in quote if a["asset_type"] == kind]
        rows = week[kind + "s"]
        samples = [(n, [r for r in records if r["asset_type"] == kind]) for n, records in fields]
        if policy == "pred_recovery":
            shifts = _recovery(pool, samples, quote[0]["round"])
        else:
            shifts = _ridge(pool, samples, {a["code"]: a["points"] for a in rows}, sprint)
        result[kind + "s"] = [dict(a, points=a["points"] + shifts.get(a["code"], 0.)) for a in rows]
    return result
