"""Score pre-lock predictions against a separate completed official Fantasy capture."""
import argparse
import csv
import json
import os
from datetime import timedelta
from collections import defaultdict
from math import isfinite, sqrt
from pathlib import Path
from statistics import mean

from scripts.p9_capture import stamp, digest, checked
from src import fantasy_market as market


def score(snapshot, manifest, demo=False):
    snapshot, manifest = Path(snapshot), Path(manifest).resolve()
    forecast_bytes, result_bytes = snapshot.read_bytes(), manifest.read_bytes()
    f, m = json.loads(forecast_bytes), json.loads(result_bytes)
    key = digest(json.dumps({k:v for k,v in f.items() if k != "bundled_at"}, sort_keys=True).encode())
    if (snapshot.name != ("demo-" if demo else "") + key + ".json" or f["schema"] != 2
            or f["synthetic"] is not demo or m.get("synthetic", False) is not demo):
        raise ValueError("Snapshot identity or cohort mismatch")
    year, rnd = f["season"], f["round"]
    lock, race = stamp(f["lock"]), stamp(f["race"])
    at = stamp(m["captured_at"])
    stages = ("PRE","FP1") if f["sprint"] else ("PRE","FP1","FP2","FP3")
    if (f["stage"] not in stages or type(f["sprint"]) is not bool or race.year != year
            or rnd < 1 or not f["event"]):
        raise ValueError("Invalid snapshot context")
    if not (lock - timedelta(days=7) <= stamp(f["market_at"]) < lock < race < stamp(m["requested_at"])
            <= stamp(m["received_at"]) <= at and lock - timedelta(days=7) <= stamp(f["cutoff"]) <= stamp(f["forecast_at"]) < lock):
        raise ValueError("Invalid observation clocks")
    if not demo and not (max(stamp(f["market_at"]), stamp(f["forecast_at"])) <=
                         stamp(f["bundled_at"]) < lock and at <= market.utc_now()):
        raise ValueError("Late bundle or future result")
    root = manifest.parents[2]
    url = f"{market.OFFICIAL}/feeds/drivers/{rnd}_en.json"
    if (m["key"] != f"official_{year}_{rnd}" or m["source_url"] != url
            or market._capture_folder(root,m) != manifest.parent
            or m["raw_sha256"] == f["raw_sha256"] or not m.get("schedule_sha256")):
        raise ValueError("Independent result capture required")
    archived = market._capture_rows(root, m)
    schedule = root / "schedules" / "revisions" / str(year) / (m["schedule_sha256"] + ".json")
    sessions = market.official_weekends(json.loads(schedule.read_bytes()))[year,rnd]
    if any("sprint" in s["SessionType"].lower() for s in sessions) != f["sprint"]:
        raise ValueError("Weekend format mismatch")
    payload = json.loads(checked(manifest.parent / "raw.json", m["raw_sha256"]))
    result = market.parse_official(payload, sessions, m["captured_at"], url)
    if not result or len(result) != m["row_count"]:
        raise ValueError("Incomplete results")
    observed = {}
    for row, frozen in zip(result, archived, strict=True):
        if (row["event"] != f["event"] or stamp(row["race_start"]) != race
                or row["points_status"] != "completed"
                or any(("" if v is None else str(v)) != frozen[k] for k,v in row.items())):
            raise ValueError("Event, completion or source mismatch")
        observed[row["asset_id"]] = row
    metadata = dict(year=year, round=rnd, event=f["event"], synthetic=demo, lock=f["lock"],
                    captured_at=m["captured_at"], snapshot_sha256=digest(forecast_bytes),
                    result_sha256=digest(result_bytes), raw_sha256=m["raw_sha256"])
    ledger = []
    for kind in ("driver", "constructor"):
        assets = [a for a in f["assets"] if a["asset_type"] == kind and a["is_active"]]
        for prefix, column in (("", "actual_points"), ("sprint_", "sprint_points")):
            predictions = f[prefix + kind + "_points"]
            if prefix and not f["sprint"]:
                if predictions:
                    raise ValueError("Unexpected sprint predictions")
                continue
            if not assets or len(predictions) != len(assets) or set(predictions) != {a["code"] for a in assets}:
                raise ValueError("Missing or duplicated forecasts")
            for asset in assets:
                row = observed.get(asset["asset_id"])
                code = asset["code"]
                if not row or (row["asset_type"], row["code"]) != (kind, code):
                    raise ValueError("Unmatched settlement")
                forecast, actual = predictions[code], row[column]
                if any(type(v) not in (int,float) or not isfinite(v) for v in (forecast, actual)):
                    raise ValueError("Missing or nonfinite points")
                ledger.append(dict(**metadata, market=kind, scope="sprint" if prefix else "weekend",
                                   asset_id=asset["asset_id"], code=code, forecast=forecast, actual=actual,
                                   error=forecast-actual))
    return ledger


def aggregate(rows, keys):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[k] for k in keys)].append(row["error"])
    for identity, errors in sorted(groups.items()):
        yield dict(zip(keys, identity), n=len(errors), mae=mean(map(abs, errors)),
                   bias=mean(errors), rmse=sqrt(mean(e*e for e in errors)))


def run(pairs, output, demo=False):
    output = Path(output).resolve()
    def reference(path):
        try:
            return os.path.relpath(Path(path).resolve(), output)
        except ValueError:
            return str(Path(path).resolve())

    ledger, seen, sources = [], set(), []
    for paths in pairs:
        rows = score(*paths, demo=demo)
        event = rows[0]["year"], rows[0]["round"]
        if event in seen:
            raise ValueError("Duplicate weekend")
        seen.add(event)
        ledger.extend(rows)
        sources.append(dict(snapshot=reference(paths[0]), result=reference(paths[1])))
    if not ledger:
        raise ValueError("No observations")
    events = [k for k in ledger[0] if k not in {"asset_id","code","forecast","actual","error"}]
    summary = ["synthetic","year","market","scope"]
    output.mkdir(exist_ok=False, parents=True)
    for name, rows in (("ledger", ledger), ("events", list(aggregate(ledger, events))),
                       ("summary", list(aggregate(ledger, summary)))):
        with (output / (name + ".csv")).open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    with (output / "pairs.json").open("x", encoding="utf8") as out:
        json.dump(sources, out, indent=2)
    return len(ledger)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pair", nargs=2, action="append", required=True, metavar=("SNAPSHOT","RESULT"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    print(run(args.pair, args.output, args.demo), "asset observations")

