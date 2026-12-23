"""Chronological pace ablations. Reconstructed market and laps, never live evidence."""
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean

import pandas as pd

from scripts import p10_accuracy as base
from scripts.p10_report import paired_error
from src.venues import resolve_venue

ARCHIVE = Path.home() / "AppData/Local/RaceWorkbench/data/historical_library"
OUT = Path("outputs/phase11/pace")
ARMS = ("circuit", "teammate", "latest", "progression")


def lap_ranks(laps, lock, codes):
    """Reject an entire session if a clean timed lap cannot be placed before cutoff."""
    required = {"LapStartUtc", "CleanPushLap", "LapTimeSeconds", "Driver"}
    if not required.issubset(laps):
        return {}
    timed = laps.loc[laps.CleanPushLap.eq(True) & (laps.LapTimeSeconds > 0)]
    if not timed.LapStartUtc.astype(str).str.contains(r"(?:Z|[+-]\d\d:\d\d)$", regex=True).all():
        return {}
    starts = pd.to_datetime(timed.LapStartUtc, errors="coerce", utc=True, format="mixed")
    ends = starts + pd.to_timedelta(timed.LapTimeSeconds, unit="s")
    if (ends.isna().any() or (ends >= lock - pd.Timedelta(minutes=30)).any()
            or (starts <= lock - pd.Timedelta(days=3)).any()):
        return {}
    best = timed.loc[timed.Driver.isin(codes)].groupby("Driver").LapTimeSeconds.min()
    if len(best) < max(2, 0.75 * len(codes)):
        return {}
    # Stretch sparse fields to the current entry list.
    return (1 + (best.rank() - 1) * (len(codes) - 1) / (len(best) - 1)).to_dict()


def practice(year, n, event, codes, evidence):
    if event["sprint"]:
        return {}, "sprint_excluded"
    lock = pd.Timestamp(event["start_times"]["qualifying"])
    if pd.isna(lock) or lock.tzinfo is None or lock.year != year:
        return {}, "unverified_time"
    sessions = []
    for stage in ("FP2", "FP3"):
        files = list((ARCHIVE / str(year)).glob(f"detailed/{n:02d}_*_{stage}/session.json"))
        if not files:
            return {}, f"missing_{stage}"
        manifest, = files
        item = json.loads(manifest.read_bytes())
        if (item["year"], item["round"], item["event"], item["session"], item["status"]) != (
                year, n, event["name"], stage, "complete"):
            raise ValueError(f"Invalid session {manifest}")
        (name, info), = [(k, v) for k, v in item["files"].items() if v["table"] == "laps"]
        source = (manifest.parent / name).resolve()
        if not source.is_relative_to(manifest.parent.resolve()) or sha256(source.read_bytes()).hexdigest() != info["sha256"]:
            raise ValueError(f"Bad lap digest {manifest}")
        laps = pd.read_csv(source)
        for col, value in dict(Year=year, Round=n, Event=event["name"], Session=stage).items():
            if not laps[col].eq(value).all():
                raise ValueError(f"Lap identity mismatch {manifest}")
        ranks = lap_ranks(laps, lock, codes)
        evidence.append(dict(year=year, round=n, stage=stage, lock=lock, sha256=info["sha256"],
                             ranks=len(ranks), downloaded=item.get("downloaded_at_utc")))
        if not ranks:
            return {}, f"insufficient_or_untimed_{stage}"
        sessions.append(ranks)
    early, late = sessions
    return {c: (early[c], late[c]) for c in early.keys() & late.keys()}, "paired"


def adjustments(code, team, key, reference, history, residuals, practice_pair):
    gaps = []
    for _, rows in history[-5:]:
        pair = {a["code"]: a[key] for a in rows if a["team"] == team and key in a}
        if code in pair and len(pair) == 2:
            gaps.append(pair[code] - mean(pair.values()))
    raw = reference[code]
    # Re-centre within the current pairing to avoid adding the existing gap twice.
    mate = mean(reference.values()) + mean(gaps) if gaps and len(reference) == 2 else raw
    late = trend = raw
    if practice_pair:
        early, late = practice_pair
        trend = late + (late - early) / 4
    return dict(circuit=raw + sum(residuals) / (3 + len(residuals)),
                teammate=raw + 0.5 * (mate - raw),
                latest=raw + 0.3 * (late - raw),
                progression=raw + 0.3 * (trend - raw))


def evaluate():
    history, data, evidence = [], [], []
    residuals = {}
    _, pins = base.engine.u.archive(base.eb55.ADAPTIVE)
    for year, count in [(2023, 22), (2024, 24), (2025, 24), (2026, 23)]:
        raw, markets, pin = base.engine.d.read_market(Path.cwd(), year)
        if pin != pins[str(year)] or len(raw["races"]) != count:
            raise ValueError("Market drift")
        for n, event in enumerate(raw["races"], 1):
            if year == 2023 and n <= count - 5:
                continue
            rnd = int(event["roundNumber"])
            if rnd != n + int(year == 2023):
                raise ValueError("Unexpected round order")
            market = base.engine.d.active(markets[rnd])
            field = [{k: a[k] for k in ("code", "asset_type", "price", "team")} for a in market]
            layout = resolve_venue(year, event["name"]).get("layout_id")
            pending = []
            if year >= 2024:
                forecast = base.predict(field, history, (year, n), event["sprint"])
                teams = {a["code"]: a["team"] for a in field if a["asset_type"] == "driver"}
                ranks, reason = practice(year, n, event, teams, evidence)
                for key in ("qualifying", "finish"):
                    for code, team in teams.items():
                        reference = {c: forecast[key][c][1] for c in teams if teams[c] == team}
                        past = residuals.get((layout, key, code), []) if layout else []
                        estimates = adjustments(code, team, key, reference, history, past, ranks.get(code))
                        pending.append(dict(year=year, round=n, event=event["name"], layout=layout,
                                            target=key, code=code, practice=reason, eligible=code in ranks,
                                            phase10=reference[code], **estimates))
            drivers = {a["id"]: a for a in raw["seasonResult"]["raceResults"][str(rnd)]["drivers"]}
            rows = base.settle(drivers, market, base.retirements(year, n, event["name"]))
            history.append(((year, n), rows))
            settled = {a["code"]: a for a in rows if "constructor" not in a}
            for record in pending:
                key, code = record["target"], record["code"]
                value = settled[code].get(key)
                if value is not None and layout:
                    residuals.setdefault((layout, key, code), []).append(value - record["phase10"])
                data.append(dict(**record, actual=value))
    return pd.DataFrame(data), pd.DataFrame(evidence)


def report(frame):
    rows = []
    for scope, subset in [("all", frame), ("paired_practice", frame[frame.eligible])]:
        for target, group in subset.dropna(subset=["actual"]).groupby("target"):
            errors = group[["phase10", *ARMS]].sub(group.actual, axis=0).abs()
            means = errors.groupby([group.year, group["round"]]).mean()
            for year in [0, 2024, 2025, 2026]:
                sample = means if not year else means[means.index.get_level_values(0) == year]
                if sample.empty:
                    continue
                for arm in ARMS:
                    delta = sample[arm] - sample.phase10
                    rows.append(dict(scope=scope, target=target, year=year, arm=arm,
                                     rounds=len(sample), wins=(delta < -1e-10).sum(),
                                     phase10=sample.phase10.mean(), candidate=sample[arm].mean(),
                                     delta=delta.mean(), se=paired_error(delta.to_dict())))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    forecasts, evidence = evaluate()
    summary = report(forecasts)
    OUT.mkdir(parents=True, exist_ok=True)
    forecasts.to_csv(OUT / "forecasts.csv", index=False)
    evidence.to_csv(OUT / "sessions.csv", index=False)
    summary.to_csv(OUT / "summary.csv", index=False)
    print(summary[summary.year == 0].to_string(index=False))
    print(forecasts.drop_duplicates(["year","round"]).practice.value_counts())

