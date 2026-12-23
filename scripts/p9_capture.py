"""Pair a frozen driver forecast with archived quotes or an explicitly requested official refresh."""
import argparse
import csv
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import io
import json
from math import isfinite
from pathlib import Path

from src import fantasy_market as market


def stamp(value):
    t = datetime.fromisoformat(value)
    if not t.tzinfo:
        raise ValueError("Explicit UTC offset required")
    return t.astimezone(timezone.utc)


def digest(data):
    return sha256(data).hexdigest()


def checked(path, checksum):
    data = path.read_bytes()
    if digest(data) != checksum:
        raise ValueError(f"Checksum mismatch for {path.name}")
    return data


def build(capture, forecast, lock, drivers, constructors, *, demo=False):
    """Use the two explicit manifest files. Never fall back to a different revision."""
    lock = stamp(lock)
    capture, forecast = Path(capture).resolve(), Path(forecast).resolve()
    cm, fm = capture.read_bytes(), forecast.read_bytes()
    m, f = json.loads(cm), json.loads(fm)
    ctx = f["context"]
    year, rnd, name = ctx["year"], ctx["round"], ctx["event"]
    race = stamp(ctx["race_start_utc"])
    if (f["category"] != "prospective" or ctx["session"] not in ("PRE", "FP1", "FP2", "FP3")
            or any(x not in ("FP1", "FP2", "FP3") for x in ctx.get("available_sessions", []))):
        raise ValueError("Expected a prospective pre-qualifying forecast")
    if (m["key"] != f"official_{year}_{rnd}" or m["source_url"] != f"{market.OFFICIAL}/feeds/drivers/{rnd}_en.json"
            or race.year != year or rnd < 1 or not name):
        raise ValueError("Unexpected event or feed")
    start = lock - timedelta(days=7)
    at, created = stamp(m["captured_at"]), stamp(f["created_at_utc"])
    cutoff = stamp(ctx["data_cutoff_utc"])
    now = market.utc_now()
    if not (start <= at < lock < race and start <= cutoff <= created < lock):
        raise ValueError("Input outside pre-lock window")
    if not demo and max(at,created) > now:
        raise ValueError("Input dated in the future")
    root = capture.parents[2]
    if market._capture_folder(root,m) != capture.parent:
        raise ValueError("Unexpected capture directory")
    raw = json.loads(checked(capture.parent / "raw.json", m["raw_sha256"]))
    rows = market._capture_rows(root,m)
    if "schedule_sha256" in m:
        if not stamp(m["requested_at"]) <= stamp(m["received_at"]) <= at:
            raise ValueError("Capture clock drift")
        schedule = root / "schedules" / "revisions" / str(year) / (m["schedule_sha256"] + ".json")
        weekend = market.official_weekends(json.loads(schedule.read_bytes()))[year,rnd]
        if any("Sprint" in r["SessionType"] for r in weekend):
            raise ValueError("Sprint coverage requires a separate forecast contract")
        qualifying = market.fantasy_lock_session(year,weekend)
        if not qualifying or lock > stamp(qualifying["SessionStartDateISO8601"]):
            raise ValueError("Lock later than qualifying or missing qualifying")
    elif year < 2027:
        # Early archived feeds predate versioned schedules. Never label them live-ready.
        weekend = [dict(SessionType="Race", Season=year, GamedayId=rnd, MeetingName=name,
                        SessionStartDateISO8601=race.isoformat(), GDStatus=1)]
    else:
        raise ValueError("Missing versioned schedule")
    parsed = market.parse_official(raw,weekend,m["captured_at"],m["source_url"])
    if len(rows) != len(parsed) or len(rows) != m["row_count"]:
        raise ValueError("Row count mismatch")
    assets, active = [], {"driver":set(), "constructor":set()}
    for a,r in zip(parsed,rows,strict=True):
        if (r["event"] != name or stamp(r["race_start"]) != race or stamp(a["race_start"]) != race
                or r["points_status"] != "unavailable" or a["points_status"] != "unavailable"
                or any(str(a[k]) != r[k] for k in ("source","season","round","event","source_url","captured_at",
                       "asset_type","asset_id","code","is_active","price"))):
            raise ValueError("Quote metadata mismatch")
        pool = active[a["asset_type"]]
        if not a["code"] or not a["price"] or a["price"] <= 0:
            raise ValueError("Invalid quote")
        if a["is_active"]:
            if a["code"] in pool:
                raise ValueError("Duplicate active code")
            pool.add(a["code"])
        assets.append({k:a[k] for k in ("asset_type","asset_id","code","team","is_active","price")})
    if drivers < 5 or constructors < 2 or [len(x) for x in active.values()] != [drivers,constructors]:
        raise ValueError("Unexpected active market size")
    for filename, checksum in f["files"].items():
        path = (forecast.parent / filename).resolve()
        if not path.is_relative_to(forecast.parent):
            raise ValueError("Invalid frozen file")
        content = checked(path,checksum)
        if filename == "simulation_summary.csv":
            summary = content
    if "simulation_summary.csv" not in f["files"]:
        raise ValueError("Missing driver forecast")
    predictions = list(csv.DictReader(io.StringIO(summary.decode("utf-8-sig"))))
    scores = {row["Driver"]:float(row["avg_fantasy_points"]) for row in predictions}
    if len(predictions) != drivers or set(scores) != active["driver"] or not all(map(isfinite,scores.values())):
        raise ValueError("Incomplete or invalid driver forecast")
    return dict(schema=1, synthetic=demo, bundled_at=now.isoformat(), season=year, round=rnd, event=name,
                race=race.isoformat(), lock=lock.isoformat(), market_at=at.isoformat(),
                forecast_at=created.isoformat(), cutoff=cutoff.isoformat(), stage=ctx["session"],
                capture_sha256=digest(cm), forecast_sha256=digest(fm), raw_sha256=m["raw_sha256"],
                rows_sha256=m["rows_sha256"], schedule_sha256=m.get("schedule_sha256"),
                summary_sha256=f["files"]["simulation_summary.csv"], assets=assets, driver_points=scores)


def save(record, folder):
    folder.mkdir(parents=True,exist_ok=True)
    key = digest(json.dumps({k:v for k,v in record.items() if k!="bundled_at"},sort_keys=True).encode())
    path = folder / (("demo-" if record["synthetic"] else "") + key + ".json")
    with path.open("x",encoding="utf8") as out:
        json.dump(record,out,indent=2,allow_nan=False)
    return path


def refresh(workspace, forecast, lock, drivers, constructors, *, fetch=None):
    """Request a new official quote only when explicitly invoked before the deadline."""
    root = market.archive_root(workspace)
    manifest = json.loads(Path(forecast).read_bytes())
    ctx = manifest["context"]
    year = ctx["year"]
    key = f"official_{year}_{ctx['round']}"
    now = market.utc_now()
    deadline = stamp(lock)
    if not (now.year == year and deadline - timedelta(days=7) <= now < deadline
            and manifest["category"] == "prospective"
            and deadline - timedelta(days=7) <= stamp(manifest["created_at_utc"]) <= now):
        raise ValueError("Forecast or deadline outside current pre-lock window")
    result = market.collect(workspace, years=[year], force=True, official_only=True, fetch=fetch)
    if not any(r["key"] == key and r["status"] == "updated" for r in result["results"]):
        raise ValueError("No fresh official capture for this forecast")
    capture = json.loads((root / "index.json").read_bytes())["captures"][key]
    if stamp(capture["requested_at"]) < now:
        raise ValueError("Stale quote")
    path = market._capture_folder(root, capture) / "manifest.json"
    record = build(path, forecast, lock, drivers, constructors)
    if stamp(record["bundled_at"]) >= deadline or market.utc_now() >= deadline:
        raise ValueError("Collection finished after lock")
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--capture")
    source.add_argument("--refresh-official", action="store_true")
    for key in ("forecast","lock"):
        parser.add_argument("--"+key,required=True)
    for key in ("drivers","constructors"):
        parser.add_argument("--"+key,required=True,type=int)
    args = vars(parser.parse_args())
    fresh = args.pop("refresh_official")
    capture = args.pop("capture")
    record = refresh(Path.cwd(), **args) if fresh else build(capture, **args)
    print(save(record, Path("outputs/phase9/snapshots")))
