"""Create an offline schema 2 forecast using explicit official capture revisions."""
import argparse
from collections import defaultdict
import csv
import io
import json
from math import isfinite
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

from scripts.p10_capture import build, checked, digest, market, stamp


def read(path, status):
    path = Path(path).resolve()
    content = path.read_bytes()
    m = json.loads(content)
    root = path.parents[2]
    _, year, rnd = m["key"].split("_")
    year, rnd = int(year), int(rnd)
    url = f"{market.OFFICIAL}/feeds/drivers/{rnd}_en.json"
    if (m["key"] != f"official_{year}_{rnd}" or m["source_url"] != url or m.get("synthetic")
            or market._capture_folder(root,m) != path.parent or not m.get("schedule_sha256")):
        raise ValueError("Invalid official source")
    archived = market._capture_rows(root,m)
    sh = m["schedule_sha256"]
    source = root/"schedules"/"revisions"/str(year)/(sh+".json")
    weekend = market.official_weekends(json.loads(checked(source,sh)))[year,rnd]
    raw = json.loads(checked(path.parent/"raw.json",m["raw_sha256"]))
    rows = market.parse_official(raw,weekend,m["captured_at"],url)
    if len(rows) != m["row_count"]:
        raise ValueError("Incomplete quote")
    for a,b in zip(rows,archived,strict=True):
        if a["points_status"] != status or any(str(v if v is not None else "") != b[k] for k,v in a.items()):
            raise ValueError("Expected matching "+status+" capture")
    at = stamp(m["captured_at"])
    requested = stamp(m["requested_at"])
    race = stamp(rows[0]["race_start"])
    if (not requested <= stamp(m["received_at"]) <= at or race.year != year
            or (status == "completed" and requested <= race)):
        raise ValueError("Bad source clock")
    return dict(rows=rows, sprint=any("sprint" in s["SessionType"].lower() for s in weekend),
                origin=(year,rnd), at=at, race=race, sha=digest(content))


def projection(current, prior):
    samples = defaultdict(list)
    for weekend in prior:
        for a in weekend["rows"]:
            if not a["is_active"]:
                continue
            total, extra = a["actual_points"], a["sprint_points"]
            if total is None or (weekend["sprint"] and extra is None) or (not weekend["sprint"] and extra):
                raise ValueError("Incomplete historical settlement")
            samples[a["asset_type"],a["code"]].append((total-(extra or 0),extra if weekend["sprint"] else None))
    out = io.StringIO()
    writer = csv.writer(out,lineterminator="\n")
    writer.writerow(["asset_type","code","regular_points","sprint_points"])
    for a in current["rows"]:
        if not a["is_active"]:
            continue
        kind, code = a["asset_type"],a["code"]
        hist = samples[kind,code]
        if not a["price"] or not isfinite(a["price"]) or a["price"] <= 0:
            raise ValueError("Invalid starting price")
        regular = mean([a["price"]] + [r for r,_ in hist[-5:]])
        sprint = [v for _,v in hist if v is not None][-3:]
        extra = mean([.25*regular]+sprint) if current["sprint"] else ""
        writer.writerow([kind,code,regular,extra])
    return out.getvalue().encode()


def project(capture, history, lock, drivers, constructors, folder):
    current = read(capture,"unavailable")
    prior = sorted((read(p,"completed") for p in history),key=lambda h:h["origin"])
    cutoff = max(w["at"] for w in [current,*prior])
    if (len({w["origin"] for w in prior}) != len(prior) or
            any(w["origin"] >= current["origin"] or w["race"] >= current["race"] for w in prior)):
        raise ValueError("Repeated or non-prior weekend")
    if not cutoff <= market.utc_now() < stamp(lock):
        raise ValueError("Clock outside pre-lock window")
    points = projection(current,prior)
    year,rnd = current["origin"]
    context = dict(year=year,round=rnd,event=current["rows"][0]["event"],session="PRE",
                   race_start_utc=current["race"].isoformat(),sprint=current["sprint"],
                   data_cutoff_utc=cutoff.isoformat())
    inputs = [dict(origin=w["origin"],manifest_sha256=w["sha"],captured_at=w["at"].isoformat())
              for w in [current,*prior]]
    manifest = dict(context=context,category="prospective",model="rolling_market_v1",inputs=inputs,
                    created_at_utc=market.utc_now().isoformat(),files={"fantasy_projection.csv":digest(points)})
    files = {"fantasy_projection.csv":points,"manifest.json":json.dumps(manifest,indent=2).encode()}
    with TemporaryDirectory() as tmp:
        for filename, data in files.items():
            (Path(tmp)/filename).write_bytes(data)
        record = build(capture,Path(tmp)/"manifest.json",lock,drivers,constructors)
        if record["capture_sha256"] != current["sha"]:
            raise ValueError("Quote changed")
    target = Path(folder)/digest(files["manifest.json"])
    target.mkdir(parents=True,exist_ok=False)
    for filename,data in files.items():
        with (target/filename).open("xb") as f:
            f.write(data)
    return target/"manifest.json"


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history",action="append",default=[])
    for key in ("capture","lock"):
        parser.add_argument("--"+key,required=True)
    for key in ("drivers","constructors"):
        parser.add_argument("--"+key,required=True,type=int)
    print(project(**vars(parser.parse_args()),folder=Path("outputs/phase10/projections")))
