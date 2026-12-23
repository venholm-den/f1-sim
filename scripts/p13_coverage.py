"""Inventory prospective Fantasy evidence without upgrading reconstructed timing."""
from math import isfinite
from pathlib import Path

import pandas as pd

from scripts import phase9 as base
from scripts.p11_retirement import snapshots
from src.app_services.beta import digest, verified_snapshot
from src.fantasy_team import market_assets

OUT = Path("outputs/phase13/coverage")
CONSTRUCTORS = "fantasy_constructor_summary.csv"


def eligible(stage, sprint, created, lock):
    return created < lock and stage in (("PRE", "FP1", "SQ") if sprint else ("PRE", "FP1", "FP2", "FP3"))


def driver_points(summary, active):
    if "avg_fantasy_points" not in summary:
        return {}, "No Fantasy points in frozen driver summary"
    points = summary.set_index("Driver", verify_integrity=True).avg_fantasy_points.to_dict()
    if not all(map(isfinite, points.values())):
        return {}, "Nonfinite driver points"
    if points.keys() != active:
        return {}, f"Driver mismatch missing {sorted(active - points.keys())} extra {sorted(points.keys() - active)}"
    return points, ""


def legacy():
    rows = []
    for source, root in [("repo", Path.cwd()), ("desktop", Path.home()/"AppData/Local/RaceWorkbench")]:
        for path in sorted((root / "outputs/history").glob("2026_*_prediction_snapshot_*.csv")):
            row = pd.read_csv(path, nrows=1).iloc[0]
            rows.append(dict(source=source, file=path.name, sha256=digest(path), round=int(row["round"]),
                             stage=row.session, created=row.snapshot_created_at,
                             reason="Legacy driver CSV, no frozen paired constructor manifest"))
    return pd.DataFrame(rows)


def run():
    if base.engine.u.digest(base.eb55.ADAPTIVE/"forecasts.json") != base.eb55.PIN:
        raise ValueError("Phase 9 archive drift")
    archive, pins = base.engine.u.archive(base.eb55.ADAPTIVE)
    data, market, pin = base.engine.d.read_market(Path.cwd(), 2026)
    if pin != pins["2026"]:
        raise ValueError("Market drift")
    events = {(2026, int(e["roundNumber"])): (e,) for e in data["races"]}
    if sorted(events) != [(2026, n) for n in range(1,24)]:
        raise ValueError("Missing chronological round")
    inventory = snapshots(events)
    older = legacy()
    evidence, rounds, drivers, teams = [], [], [], []
    for key in sorted(events):
        year, n = key
        event, = events[key]
        timed = archive.get(key, {}).get("timing", "missing")
        quote = base.engine.d.active(market[n])
        active = {a["code"] for a in quote if a["asset_type"] == "driver"}
        constructors = {a["code"] for a in quote if a["asset_type"] == "constructor"}
        candidates = []
        for snap in inventory[(inventory.year == year) & (inventory["round"] == n)].itertuples():
            files = verified_snapshot(snap.folder.parent)["files"]
            source = snap.folder.parent / "source" / CONSTRUCTORS
            summary = pd.read_csv(snap.folder / "simulation_summary.csv")
            if eligible(snap.stage, event["sprint"], snap.created, snap.lock):
                points, reason = driver_points(summary, active)
            else:
                points, reason = {}, "Late or ineligible stage"
            pair = {}
            if points and CONSTRUCTORS in files:
                table = pd.read_csv(snap.folder / CONSTRUCTORS)
                _, assets, missing = market_assets(quote, summary, table)
                if not missing and len(assets) == len(constructors) and {a["code"] for a in assets} == constructors:
                    pair = {a["code"]:a["points"] for a in assets}
                else:
                    reason = "Constructor coverage mismatch"
            elif points:
                reason = "Constructor file outside frozen manifest" if source.is_file() else "No constructor file"
            if points:
                candidates.append((bool(pair), snap.created, snap, points, pair, reason))
            evidence.append(dict(round=n, stage=snap.stage, source=snap.source, run=snap.folder.parent.name,
                                 created=snap.created, cutoff=snap.cutoff, lock=snap.lock, manifest=snap.manifest,
                                 summary=files["simulation_summary.csv"], constructor=files.get(CONSTRUCTORS,""),
                                 unsealed_constructor=digest(source) if source.is_file() else "",
                                 eligible_drivers=len(points), eligible_constructors=len(pair), reason=reason))
        legacy_count = int((older["round"] == n).sum()) if not older.empty else 0
        reason = "No prospective frozen forecast"
        if any(e["round"] == n for e in evidence):
            reason = " / ".join(sorted({e["reason"] for e in evidence if e["round"] == n}))
        grade = "none"
        if candidates:
            paired, _, snap, points, pair, reason = max(candidates, key=lambda r:r[:2])
            grade = "paired" if paired else "driver_only"
            if timed != "timed":
                for sink, values in ((drivers, points), (teams, pair)):
                    sink.extend(dict(year=year, round=n, code=c, points=v, stage=snap.stage, manifest=snap.manifest)
                                for c,v in sorted(values.items()))
        rounds.append(dict(year=year, round=n, event=event["name"], phase9=timed,
                           prospective=grade, reason=reason, legacy=legacy_count))
    OUT.mkdir(exist_ok=True, parents=True)
    cols = ["year","round","code","points","stage","manifest"]
    pd.DataFrame(drivers, columns=cols).to_csv(OUT/"drivers.csv", index=False)
    pd.DataFrame(teams, columns=cols).to_csv(OUT/"constructors.csv", index=False)
    pd.DataFrame(evidence).to_csv(OUT/"inventory.csv", index=False)
    older.to_csv(OUT/"legacy.csv", index=False)
    pd.DataFrame(rounds).to_csv(OUT/"rounds.csv", index=False)
    print(len(evidence), len(older), len(drivers), len(teams))


if __name__ == "__main__":
    run()
