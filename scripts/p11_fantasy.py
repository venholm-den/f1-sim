"""Offline, lock-time driver utility overlays on the Phase 9 recent-error selector."""
import argparse
import csv
from functools import lru_cache
from math import isfinite
from pathlib import Path
from statistics import mean

from scripts import phase9

ROOT = Path("outputs/phase11")
RISK = ROOT / "retirement/predictions.csv"
PACE = ROOT / "pace/forecasts.csv"
PINS = {
    RISK: "7cff588fbec5a0f5d30b8be99f99a0740505977c009de1cbf3af348128b988e1",
    PACE: "73ed1c92e629266bff9535a62a5e4041e997d0961895e30b9d0b913f1ffeb546",
}
POLICIES = dict.fromkeys(("recent", "risk", "excess", "placebo", "practice", "combined"), ("recent", ""))


@lru_cache(maxsize=1)
def features():
    risk, pace = {}, {}
    for path, data in ((RISK, risk), (PACE, pace)):
        if phase9.engine.u.digest(path) != PINS[path]:
            raise ValueError("Forecast drift")
        with path.open(encoding="utf8") as stream:
            for row in csv.DictReader(stream):
                if path == PACE and row["target"] != "finish":
                    continue
                group = data.setdefault((int(row["year"]), int(row["round"])), {})
                code = row["code"]
                value = (float(row["probability"]) if path == RISK else
                         float(row["phase10"]) - float(row["latest"]))
                if code in group or not isfinite(value) or (path == RISK and not 0 <= value <= 1):
                    raise ValueError("Invalid driver forecast")
                group[code] = value
    if len(risk) != 71 or risk.keys() != pace.keys() or any(risk[k].keys() != pace[k].keys() for k in risk):
        raise ValueError("Forecast coverage mismatch")
    return risk, pace


def shifts(policy, risk, pace, prior, penalty):
    """Estimate race-only exposure from five prior weekends. Never reprice sprint points."""
    if policy not in POLICIES:
        raise ValueError("Unknown overlay")
    center = mean(risk.values())
    if center >= 1:
        raise ValueError("No finishers")
    codes = sorted(risk)
    if policy == "placebo":
        risk = dict(zip(codes, [risk[c] for c in codes[1:] + codes[:1]]))
    changes = {}
    for code in codes:
        delta = 0.
        if policy in ("risk", "excess", "combined", "placebo"):
            history = [week[code]["race_points"] for week in prior[-5:] if code in week]
            exposure = max(0., mean(history or [0.]) - penalty)
            delta = (center - risk[code]) * exposure / (1 - center)
            if policy == "excess":
                delta = min(0., delta)
        if policy in ("practice", "combined"):
            # One utility point per expected position, an experimental proxy.
            delta += pace[code]
        changes[code] = delta
    return changes


def adjust(policy, year, rnd, week, prior):
    if policy == "recent":
        return week
    risk, pace = features()
    penalty = phase9.engine.u.fantasy_scoring_for_season(year)["dnf_penalty"]
    change = shifts(policy, risk[year, rnd], pace[year, rnd], prior, penalty)
    return dict(week, drivers=[dict(a, points=a["points"] + change[a["code"]]) for a in week["drivers"]])


def run(folder):
    pins = {**PINS, **{p: phase9.engine.u.digest(p) for p in (Path(__file__), Path(phase9.__file__))}}
    phase9.run(folder, policies=POLICIES, adjust=adjust, extra_pins=pins)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    run(parser.parse_args().folder)
