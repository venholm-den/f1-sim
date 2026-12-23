"""Read-only search for additional pre-lock evidence, independent of season scoring."""
import csv
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path

from scripts import expanded_history, phase6

BASE = Path("outputs/phase6/r1/replay.json")
PIN = "48043ef1c614350f95c9cfcdbd263428c4989287156bc5e1f278f1976dfcab2f"
OUT = Path("outputs/phase7")


def drivers(path, year, event, lock, active):
    m = json.loads(path.read_bytes())
    c = m["context"]
    if (m["category"] != "prospective" or c["year"] != year or c["event"] != event["name"]
            or c["round"] != int(event["roundNumber"]) or event["sprint"]
            or c["session"] not in ("PRE", "FP1", "FP2", "FP3")):
        return None
    created = datetime.fromisoformat(m["created_at_utc"])
    cutoff = datetime.fromisoformat(c["data_cutoff_utc"])
    if not (cutoff.tzinfo and created.tzinfo and lock - timedelta(days=7) <= cutoff <= created < lock):
        return None
    file = path.parent / "simulation_summary.csv"
    if sha256(file.read_bytes()).hexdigest() != m["files"][file.name]:
        raise ValueError("Frozen checksum mismatch")
    with file.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if (len(rows) != len(active) or {r["Driver"] for r in rows} != active
            or not all(r.get("avg_fantasy_points") and isfinite(float(r["avg_fantasy_points"])) for r in rows)):
        return None
    return created, c["session"], sha256(path.read_bytes()).hexdigest()


def practice(paths, event, lock, market, active):
    reasons = []
    for stage in (["FP1"] if event["sprint"] else ["FP3", "FP2", "FP1"]):
        for label, path in paths.get(stage, []):
            try:
                current, timing = expanded_history.session(path, event["name"], lock, {})
                if timing != "timed":
                    raise ValueError("No UTC clock")
                roster = expanded_history.eligible_market(current, market)
                if {a["code"] for a in roster} != active:
                    raise ValueError("Incomplete active market")
                end = current.t0_date + expanded_history.pd.to_timedelta(current.session_status.Time.iloc[-1])
                if end >= lock:
                    raise ValueError("Too late")
                return label, stage, end.isoformat(), sha256(path.read_bytes()).hexdigest(), ""
            except (ValueError, KeyError) as exc:
                reasons.append(f"{label} {stage} {exc}")
    return "", "", "", "", " | ".join(reasons) or "No matching practice archive"


def run():
    data = BASE.read_bytes()
    if sha256(data).hexdigest() != PIN:
        raise ValueError("Reference drift")
    reference = {(r["year"], r["round"]): r for r in json.loads(data)["decisions"]
                 if r["policy"] == "ridge_rank_pace"}
    sessions = defaultdict(lambda: defaultdict(list))
    manifests = defaultdict(list)
    roots = {"main": Path.cwd(), "desktop": Path.home() / "AppData/Local/RaceWorkbench",
             "recovery": Path.home() / "OneDrive/Documents/GitHub/f1-sim"}
    for label, root in roots.items():
        for p in sorted((root / "data/historical_library").glob("202[456]/detailed/*/session.json")):
            m = json.loads(p.read_bytes())
            sessions[m["year"], m["round"]][m["session"]].append((label, p))
        for p in sorted((root / "outputs/app_runs").glob("*/frozen/manifest.json")):
            c = json.loads(p.read_bytes())["context"]
            manifests[c["year"], c["round"]].append((label, p))
    rows = []
    origins, pins = phase6.engine.u.archive(phase6.eb55.ADAPTIVE)
    for year, count in [(2024, 24), (2025, 24), (2026, 23)]:
        raw, market, source = phase6.engine.d.read_market(Path.cwd(), year)
        if source != pins[str(year)]:
            raise ValueError("Market drift")
        events = sorted(raw["races"], key=lambda e: int(e["roundNumber"]))
        if [int(e["roundNumber"]) for e in events] != list(range(1, count+1)):
            raise ValueError("Calendar drift")
        for rnd, event in enumerate(events, 1):
            key = year, rnd
            ref = reference[key]
            timing = origins.get(key, {}).get("timing", "missing")
            if (ref["event"], ref["timing"]) != (event["name"], timing):
                raise ValueError("Evidence drift")
            start = event["start_times"]["sprint" if event["sprint"] else "qualifying"]
            lock = datetime.fromisoformat(start) - timedelta(minutes=15)
            if not lock.tzinfo:
                raise ValueError("Naive cutoff")
            assets = phase6.engine.d.active(market[rnd])
            active = {a["code"] for a in assets}
            pool = {a["code"] for a in assets if a["asset_type"] == "driver"}
            label, stage, end, digest, reason = practice(sessions[key], event, lock, market[rnd], active)
            extra = [(candidate, root) for root, path in manifests[key]
                     if (candidate := drivers(path, year, event, lock, pool))]
            (created, forecast, checksum), origin = max(extra) if extra else (("", "", ""), "")
            rows.append(dict(year=year, round=rnd, event=event["name"], timing=timing,
                             proxy=lock.isoformat(), practice_source=label, practice=stage, end=end,
                             manifest_sha256=digest, exclusion=reason, frozen_source=origin,
                             frozen_driver_stage=forecast, created=str(created), frozen_sha256=checksum))
    with (OUT / "coverage.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    notes = ["# Phase 7 evidence audit", "",
             "The main checkout, RaceWorkbench desktop and recovery archives were scanned for detailed sessions and frozen prospective summaries. Original hybrid categories remain fixed. The cutoff proxy is 15 minutes before Sprint or qualifying. Timed practice requires an intact session manifest and data checksums, terminal status, consistent UTC lap clock and a matching active market. Practice completion does not prove a forecast was published or actionable at lock. Frozen driver summaries require a matching roster, finite Fantasy points, verified summary checksum and cutoff ≤ creation before the proxy within seven days. Sprint race-only summaries are excluded. Neither source alone establishes full hybrid coverage.", ""]
    for year in (2024, 2025, 2026):
        season = [r for r in rows if r["year"] == year]
        counts = Counter(r["timing"] for r in season)
        gaps = [r for r in season if r["timing"] != "timed"]
        notes.extend([f"## {year} · {counts['timed']} timed, {counts['stage_only']} stage only, {counts['missing']} missing", ""])
        for kind in ("practice", "frozen_driver_stage"):
            found = [f"R{r['round']} {r[kind]}" for r in gaps if r[kind]]
            notes.append(f"- {kind} on unresolved weekends — " + (", ".join(found) or "none"))
        notes.append("")
    (OUT / "coverage.md").write_text("\n".join(notes), encoding="utf8")
    print("\n".join(notes[4:]))


if __name__ == "__main__":
    run()

