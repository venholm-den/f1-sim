"""Chronological price and residual overlays, offline only."""
import argparse
import csv
import json
from functools import lru_cache
from math import isfinite, sqrt
from pathlib import Path
from statistics import median
from unittest.mock import patch

from scripts import p11_audit, phase9
from scripts.p6_forecast import _history

SHIFTS = Path("outputs/phase12/calibration/shifts.csv")
PIN = "2f8a39278f3e97c0d891990f0ed0abd6315a81ce33065e2cfe65f644b9d66324"
ARMS = ("recent", "calibrated", "claude", "qwen", "growth", "combined", "defensive", "carry")
POLICIES = dict.fromkeys(ARMS, ("recent", ""))


@lru_cache(maxsize=1)
def inputs():
    if phase9.engine.u.digest(SHIFTS) != PIN or phase9.engine.u.digest(phase9.BASE) != phase9.PIN:
        raise ValueError("Input drift")
    shifts = {}
    with SHIFTS.open(encoding="utf8") as stream:
        for row in csv.DictReader(stream):
            key = int(row["year"]), int(row["round"]), row["code"]
            shift = float(row["risk"]) + float(row["practice"])
            if not isfinite(shift) or key in shifts:
                raise ValueError("Invalid adjustment")
            shifts[key] = shift
    if len(shifts) != 1465:
        raise ValueError("Incomplete driver data")
    timing = {(r["year"], r["round"]): r["timing"]
              for r in json.loads(phase9.BASE.read_bytes())["decisions"]}
    return shifts, timing


def outlook(asset, history, future, policy):
    """Current price is known. Use only earlier published moves to estimate the next one."""
    moves = [week[asset["code"]]["price_change"] for week in history[-5:]
             if asset["code"] in week and week[asset["code"]]["price_change"] is not None]
    if future <= 0 or len(moves) < 3:
        return 0.
    if not all(map(isfinite, moves)) or asset["price"] <= 0:
        raise ValueError("Invalid price history")
    drift = median(moves)
    mad = median(abs(value - drift) for value in moves)
    if policy == "claude":
        return .1 * drift * future * (future + 1) / 2
    if policy == "qwen":
        return (future + 1) / 5 * (drift - .5 * mad) / sqrt(asset["price"])
    if policy == "defensive":
        return future * min(0., drift - .5 * mad)
    if policy == "carry":
        return future * (drift - .5 * mad) / (1 + future)
    if policy in ("growth", "combined"):
        return future * drift
    return 0.


def adjust(policy, year, rnd, week, prior):
    if policy == "recent":
        return week
    if policy not in POLICIES:
        raise ValueError("Unknown arm")
    shifts, timing = inputs()
    history = _history(dict(week, season=year, round=rnd), prior)
    future = min(4, (23 if year == 2026 else 24) - rnd)
    # Leave the existing timed three-week planner in charge of future value.
    fallback = timing[year, rnd] != "timed"
    output = dict(week)
    for kind in ("drivers", "constructors"):
        output[kind] = []
        for asset in week[kind]:
            delta = outlook(asset, history, future, policy) if fallback else 0.
            if kind == "drivers" and policy in ("calibrated", "combined"):
                delta += shifts[year, rnd, asset["code"]]
            output[kind].append(dict(asset, points=asset["points"] + delta))
    return output


def audit(folder):
    with patch.object(p11_audit, "TARGET", 6201):
        p11_audit.report(folder)


def run(folder):
    pins = {SHIFTS: PIN, **{p: phase9.engine.u.digest(p) for p in
            (Path(__file__), Path(phase9.__file__), Path(p11_audit.__file__))}}
    phase9.run(folder, policies=POLICIES, adjust=adjust, extra_pins=pins)
    audit(folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--audit", action="store_true")
    args = parser.parse_args()
    (audit if args.audit else run)(args.folder)
