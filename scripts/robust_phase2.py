"""Offline paired test of bounded historical residuals on the 5,682-point policy."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
from statistics import median, quantiles
from math import sqrt
from functools import partial
from types import SimpleNamespace
import sys

from scripts import audit57, cc57_form, challenge57, weight55

ARCHIVE = Path("outputs/target57/form/replay.json")
PIN = "972d3fa144b6335e552ced807378a0138f5c6d6fe13370f12ff1c8c83654942f"
BASELINE = "form_own"
PARAMS = {
    BASELINE: (),
    "robust_race": ("race_points",),
    "robust_both": ("race_points", "qualifying_points"),
}


def bounded(field, components):
    """Limit extreme market-relative results within an asset type and weekend.

    Use conventional Tukey fences, then redistribute the clipped excess in
    proportion to price so the historical component total stays fixed. Only
    the form correction sees these copies. Settlement uses original outcomes.
    """
    result = {code: dict(asset) for code, asset in field.items()}
    for kind in cc57_form.TYPES:
        rows = [row for row in result.values()
                if row["asset_type"] == kind and (row.get("price") or 0) > 0]
        if len(rows) < 4:
            continue
        total = sum(row["price"] for row in rows)
        for component in components:
            if any(row.get(component) is None for row in rows):
                continue
            rate = sum(row[component] for row in rows) / total
            errors = [row[component] - rate * row["price"] for row in rows]
            low, _, high = quantiles(errors, method="inclusive")
            margin = 1.5 * (high - low)
            if margin <= 0:
                continue
            changes = [min(high + margin, max(low - margin, e)) - e for e in errors]
            correction = sum(changes) / total
            for row, change in zip(rows, changes, strict=True):
                row[component] += change - correction * row["price"]
    return result


def project(policy, week, quote, prior, sprint):
    cutoff = quote[0]["season"], quote[0]["round"]
    if any(not cc57_form.before(field, cutoff) for field in prior):
        raise ValueError("Historical field overlaps decision")
    components = PARAMS[policy]
    if components:
        prior = [bounded(field, components) for field in prior]
    return cc57_form.project(BASELINE, week, quote, prior, sprint)


def adjust(policy, gains, events, rnd, state):
    """Shrink distant positive gains to the median of today's positive opportunities."""
    chips = {c for week in gains for c in week if c != "final_fix"}
    centres = {}
    for chip in chips:
        values = [week[chip] for week in gains if week.get(chip, 0) > 0]
        if values:
            centres[chip] = median(values)
    result = [dict(week) for week in gains]
    for distance, week in enumerate(result, 1):
        if distance == 1:
            continue
        for chip, centre in centres.items():
            if week.get(chip, 0) > 0:
                week[chip] = round(centre + (week[chip] - centre) / sqrt(distance), 6)
    return result


def season(year, *, calendar):
    if calendar:
        name = "calendar_horizon"
        module = SimpleNamespace(PARAMS=(BASELINE, name), adjust=adjust,
                                 project=lambda policy, *args: project(BASELINE, *args))
        return challenge57.season("form", year, module=module, calendar_policies=(name,))
    return challenge57.season("form", year, module=sys.modules[__name__])


def run(output, *, calendar=False):
    pins = {ARCHIVE: PIN, challenge57.BASE: challenge57.PIN, **weight55.PINS}
    digest = challenge57.engine.u.digest
    if any(digest(path) != value for path, value in pins.items()):
        raise ValueError("Archive drift")
    expected = [r for r in json.loads(ARCHIVE.read_bytes())["decisions"]
                if r["policy"] in (challenge57.CONTROL, BASELINE)]
    years = (2026, 2025, 2024)
    if calendar:
        rows = [row for year in years for row in season(year, calendar=True)]
    else:
        with ProcessPoolExecutor(3) as pool:
            rows = [row for part in pool.map(partial(season, calendar=False), years) for row in part]
    if expected != [r for r in rows if r["policy"] in (challenge57.CONTROL, BASELINE)]:
        raise ValueError("Archived controls changed")
    sources = [Path(m.__file__) for m in (challenge57, cc57_form, weight55, audit57,
                                         challenge57.engine, sys.modules[__name__])]
    hashes = {str(p): digest(p) for p in [*pins, *sources]}
    output.mkdir(parents=True, exist_ok=False)
    (output / "replay.json").write_text(json.dumps(
        dict(activated=False, hashes=hashes, decisions=rows),
        allow_nan=False, indent=2), encoding="utf8")
    annual = audit57.compare(output / "results", [output])
    print(annual.to_string())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--calendar", action="store_true")
    args = parser.parse_args()
    run(args.output, calendar=args.calendar)
