"""Seal pre-lock driver and constructor projections against a timestamped official quote."""
import argparse
import csv
from datetime import timedelta
import io
import json
from math import isfinite
from pathlib import Path

from scripts.p9_capture import checked, digest, market, save, stamp


def projections(content, active, sprint):
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
    if reader.fieldnames != ["asset_type", "code", "regular_points", "sprint_points"]:
        raise ValueError("Unexpected projection columns")
    full, partial = ({"driver": {}, "constructor": {}} for _ in range(2))
    for row in reader:
        kind, code = row["asset_type"], row["code"]
        if None in row or kind not in active or code not in active[kind] or code in full[kind]:
            raise ValueError("Unexpected or duplicate asset")
        if row["sprint_points"] is None or bool(row["sprint_points"]) != sprint:
            raise ValueError("Sprint coverage mismatch")
        regular = float(row["regular_points"])
        extra = float(row["sprint_points"]) if sprint else 0.
        if not all(map(isfinite, (regular, extra, regular+extra))):
            raise ValueError("Invalid points")
        full[kind][code] = regular + extra
        if sprint:
            partial[kind][code] = extra
    if any(set(full[k]) != active[k] for k in active):
        raise ValueError("Incomplete forecast")
    return dict(driver_points=full["driver"], constructor_points=full["constructor"],
                sprint_driver_points=partial["driver"], sprint_constructor_points=partial["constructor"])


def build(capture, forecast, lock, drivers, constructors, *, demo=False):
    capture, forecast = Path(capture).resolve(), Path(forecast).resolve()
    cm, fm = capture.read_bytes(), forecast.read_bytes()
    m, f = json.loads(cm), json.loads(fm)
    ctx = f["context"]
    year, rnd, name = ctx["year"], ctx["round"], ctx["event"]
    race, deadline = stamp(ctx["race_start_utc"]), stamp(lock)
    start = deadline - timedelta(days=7)
    at, created = stamp(m["captured_at"]), stamp(f["created_at_utc"])
    cutoff = stamp(ctx["data_cutoff_utc"])
    if (not start <= cutoff <= created < deadline < race or not start <= at < deadline
            or not stamp(m["requested_at"]) <= stamp(m["received_at"]) <= at):
        raise ValueError("Invalid pre-lock timestamps")
    root = capture.parents[2]
    if (market._capture_folder(root, m) != capture.parent or not m.get("schedule_sha256")
            or m["key"] != f"official_{year}_{rnd}" or race.year != year or rnd < 1 or not name
            or m["source_url"] != f"{market.OFFICIAL}/feeds/drivers/{rnd}_en.json"):
        raise ValueError("Unexpected capture or event")
    rows = market._capture_rows(root, m)
    schedule = root / "schedules" / "revisions" / str(year) / (m["schedule_sha256"]+".json")
    weekend = market.official_weekends(json.loads(checked(schedule, m["schedule_sha256"])))[year,rnd]
    sprint = any("sprint" in r["SessionType"].lower() for r in weekend)
    if sprint and year != 2026:
        # A caller-supplied deadline is mandatory. Never infer a future Sprint start from SQ.
        bounds = [r for r in weekend if r["SessionType"] == "Sprint"]
    else:
        bounds = [market.fantasy_lock_session(year, weekend)]
    if (len(bounds) != 1 or not bounds[0] or deadline > stamp(bounds[0]["SessionStartDateISO8601"])
            or any(r["MeetingName"] != name for r in weekend)):
        raise ValueError("Invalid lock or schedule")
    stages = ("FP1",) if sprint else ("FP1","FP2","FP3")
    if (f["category"] != "prospective" or ctx["sprint"] is not sprint
            or ctx["session"] not in ("PRE", *stages)
            or any(x not in stages for x in ctx.get("available_sessions", []))):
        raise ValueError("Unexpected forecast stage or format")
    raw = json.loads(checked(capture.parent/"raw.json", m["raw_sha256"]))
    parsed = market.parse_official(raw, weekend, m["captured_at"], m["source_url"])
    if len(rows) != m["row_count"]:
        raise ValueError("Incomplete market")
    active = {"driver":set(), "constructor":set()}
    assets = []
    for a, r in zip(parsed, rows, strict=True):
        if (stamp(a["race_start"]) != race or a["points_status"] != "unavailable"
                or any(str(v if v is not None else "") != r[k] for k,v in a.items())):
            raise ValueError("Quote mismatch or settled points")
        if not a["code"] or not a["price"] or a["price"] <= 0 or not isfinite(a["price"]):
            raise ValueError("Invalid price or code")
        if a["is_active"]:
            bucket = active[a["asset_type"]]
            if a["code"] in bucket:
                raise ValueError("Duplicate active code")
            bucket.add(a["code"])
        assets.append({k:a[k] for k in ("asset_type","asset_id","code","team","is_active","price")})
    if drivers < 5 or constructors < 2 or (len(active["driver"]),len(active["constructor"])) != (drivers, constructors):
        raise ValueError("Unexpected market size")

    summary = None
    for filename, checksum in f["files"].items():
        path = (forecast.parent/filename).resolve()
        if not path.is_relative_to(forecast.parent):
            raise ValueError("Invalid frozen file")
        data = checked(path, checksum)
        if filename == "fantasy_projection.csv":
            summary = data
    if not summary:
        raise ValueError("Missing forecast")
    scores = projections(summary, active, sprint)
    now = market.utc_now()
    if not demo and not max(created,at) <= now < deadline:
        raise ValueError("Cannot seal outside live pre-lock window")
    return dict(schema=2, synthetic=demo, bundled_at=now.isoformat(), season=year, round=rnd, event=name,
                race=race.isoformat(), lock=deadline.isoformat(), market_at=at.isoformat(),
                forecast_at=created.isoformat(), cutoff=cutoff.isoformat(), stage=ctx["session"], sprint=sprint,
                capture_sha256=digest(cm), forecast_sha256=digest(fm), raw_sha256=m["raw_sha256"],
                rows_sha256=m["rows_sha256"], schedule_sha256=m["schedule_sha256"],
                summary_sha256=digest(summary), assets=assets, **scores)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("capture","forecast","lock"):
        parser.add_argument("--"+key, required=True)
    for key in ("drivers","constructors"):
        parser.add_argument("--"+key, required=True, type=int)
    print(save(build(**vars(parser.parse_args())), Path("outputs/phase10/snapshots")))
