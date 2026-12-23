"""Offline driver Fantasy MAE study. No live model or lineup changes."""
import argparse
import csv
from datetime import datetime, timedelta
import json
from math import isfinite
from pathlib import Path
from statistics import mean

from scripts import unified_replay as u
from scripts.coverage55 import ADAPTIVE, PIN, REPORT, REPORT_HASH, eligible

PROTOCOL = "9cd375f9739351d5f07890a13c05e3fc413da78ab73e8d03dd1dd80095538617"


def vector(rows, codes, key, value):
    values = {r[key]: float(r[value]) for r in rows}
    if (not codes or len(rows) != len(codes) or set(values) != codes
            or not all(map(isfinite, values.values()))):
        raise ValueError("Invalid driver field")
    return values


def frozen(manifests, event, lock, codes):
    """Newest complete summary per stage. Sprint scoring is absent from these files."""
    candidates = [(path, m) for path, m in manifests if eligible(m, event, lock)]
    found, skipped = {}, []
    for path, m in sorted(candidates, key=lambda pair: datetime.fromisoformat(pair[1]["created_at_utc"])):
        file = path.parent / "simulation_summary.csv"
        sha = u.digest(file)
        if sha != m["files"][file.name]:
            raise ValueError("Changed frozen summary")
        with file.open(encoding="utf-8-sig") as stream:
            reader = csv.DictReader(stream)
            info = dict(round=m["context"]["round"], stage=m["context"]["session"], path=str(path))
            if "avg_fantasy_points" not in (reader.fieldnames or []):
                skipped.append(dict(info, reason="No Fantasy projection"))
                continue
            rows = list(reader)
            field = {r["Driver"] for r in rows}
            if field != codes:
                skipped.append(dict(info, reason="Driver mismatch", missing=sorted(codes-field),
                                    extra=sorted(field-codes)))
                continue
            values = vector(rows, codes, "Driver", "avg_fantasy_points")
        found[m["context"]["session"]] = dict(
            points=values, created=m["created_at_utc"], cutoff=m["context"]["data_cutoff_utc"],
            path=str(path), manifest_sha256=u.digest(path), summary_sha256=sha)
    return found, skipped


def challenger(hybrid, stage, summaries):
    if stage != "FP3" or stage not in summaries:
        return hybrid.copy()
    frozen_points = summaries[stage]["points"]
    return {code: (points + frozen_points[code]) / 2 for code, points in hybrid.items()}


def mae(points, actual):
    if points.keys() != actual.keys():
        raise ValueError("Mismatched driver identities")
    return mean(abs(pred - actual[code]) for code, pred in points.items())


def aggregate(rows, metrics):
    if len({r["round"] for r in rows}) != len(rows):
        raise ValueError("Duplicate weekend")
    return dict(rounds=[r["round"] for r in rows], n=len(rows),
                **{key: mean(r[key] for r in rows) for key in metrics}) if rows else {"n": 0}


def run(output):
    if (u.digest(REPORT) != REPORT_HASH or u.digest(ADAPTIVE / "forecasts.json") != PIN
            or u.digest(ADAPTIVE / "protocol.json") != PROTOCOL):
        raise ValueError("Archive inputs changed")
    archive, sources = u.archive(ADAPTIVE)
    stages = {x["round"]: x for x in json.loads(REPORT.read_bytes())["weekends"]
              if x["year"] == 2026 and x["timing"] == "timed"}
    data, market, source = u.read_market(Path.cwd(), 2026)
    if source != sources["2026"]:
        raise ValueError("Market source changed")
    manifests = [(path, json.loads(path.read_bytes()))
                 for path in sorted(Path("outputs/app_runs").glob("*/frozen/manifest.json"))]
    paired, independent, evidence, exclusions = [], [], [], []
    events = sorted(data["races"], key=lambda e: int(e["roundNumber"]))
    for event in events:
        n = int(event["roundNumber"])
        start = event["start_times"]["sprint" if event["sprint"] else "qualifying"]
        lock = datetime.fromisoformat(start) - timedelta(minutes=15)
        drivers = [a for a in u.active(market[n]) if a["asset_type"] == "driver"]
        codes = {a["code"] for a in drivers}
        summaries, skipped = frozen(manifests, event, lock, codes)
        exclusions.extend(skipped)
        item = archive.get((2026, n), {})
        timed = item.get("timing") == "timed"
        if timed != (n in stages):
            raise ValueError("Inconsistent timing evidence")
        if not timed and not summaries:
            continue
        record = dict(round=n, event=event["name"], proxy=lock.isoformat(), summaries=summaries)
        if timed:
            meta = stages[n]
            if (meta["event"] != event["name"] or item["event"] != event["name"]
                    or datetime.fromisoformat(meta["cutoff_proxy"]) != lock):
                raise ValueError("Inconsistent forecast origin")
            stage = meta["stage"]
            hybrid = vector(item["direct"]["drivers"], codes, "code", "points")
            candidate = challenger(hybrid, stage, summaries)
            record.update(stage=stage, hybrid=hybrid, candidate=candidate)
        actual = vector(drivers, codes, "code", "actual_points")
        if any(a["points_status"] != "completed" for a in drivers):
            raise ValueError("Unsettled weekend")
        record["actual"] = actual
        evidence.append(record)
        if timed:
            paired.append(dict(round=n, stage=stage, matched=stage == "FP3" and stage in summaries,
                               hybrid=mae(hybrid, actual), candidate=mae(candidate, actual)))
        for name, summary in summaries.items():
            independent.append(dict(round=n, stage=name, supplemental=not timed,
                                    frozen=mae(summary["points"], actual)))

    metrics = ["hybrid", "candidate"]
    result = dict(activated=False, forecast_sha256=PIN, report_sha256=REPORT_HASH,
                  protocol_sha256=PROTOCOL, market=source, script_sha256=u.digest(Path(__file__)),
                  excluded_standard=exclusions, paired=paired, all_timed=aggregate(paired, metrics),
                  matched=aggregate([r for r in paired if r["matched"]], metrics),
                  by_stage={s: aggregate([r for r in paired if r["stage"] == s], metrics)
                            for s in sorted({r["stage"] for r in paired})},
                  frozen_only=independent,
                  frozen_by_stage={s: aggregate([r for r in independent if r["stage"] == s], ["frozen"])
                                   for s in ("PRE", "FP1", "FP2", "FP3")},
                  supplemental_fp3=aggregate([r for r in independent if r["supplemental"]
                                              and r["stage"] == "FP3"], ["frozen"]))
    output.mkdir(parents=True, exist_ok=False)
    for name, rows in [("report", result), ("drivers", evidence)]:
        (output / f"{name}.json").write_text(json.dumps(rows, indent=2, allow_nan=False), encoding="utf8")
    print(result["all_timed"], result["matched"], result["frozen_by_stage"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output)

