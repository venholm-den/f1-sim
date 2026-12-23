"""Pair archived simulator DNF forecasts with rolling Phase 10 probabilities."""
import json
from pathlib import Path
from statistics import mean

from src.app_services.beta import verified_snapshot, digest

import pandas as pd

from scripts import p10_accuracy as p10

OUT = Path("outputs/phase11/retirement")


def replay():
    prior, predictions, events = [], [], {}
    _, pins = p10.engine.u.archive(p10.eb55.ADAPTIVE)
    for year, count in [(2023,22),(2024,24),(2025,24),(2026,23)]:
        raw, markets, pin = p10.engine.d.read_market(Path.cwd(), year)
        if pin != pins[str(year)] or len(raw["races"]) != count:
            raise ValueError("Market drift")
        for n, event in enumerate(raw["races"],1):
            rnd = int(event["roundNumber"])
            if rnd != (n+1 if year == 2023 and n >= 6 else n):
                raise ValueError("Unexpected round order")
            if year == 2023 and n <= count-5:
                continue
            market = p10.engine.d.active(markets[rnd])
            field = [{k:a[k] for k in ("code","asset_type","price","team")} for a in market]
            if year >= 2024:
                pred = p10.predict(field, prior, (year,n), event["sprint"])["dnf"]
                predictions.extend(dict(year=year, round=n, code=c, probability=p) for c, (_,p) in pred.items())
            outcomes = p10.retirements(year,n,event["name"])
            events[year,n] = (event, outcomes, field, prior[-6:])
            drivers = {a["id"]:a for a in raw["seasonResult"]["raceResults"][str(rnd)]["drivers"]}
            prior.append(((year,n), p10.settle(drivers, market, outcomes)))
    frame = pd.DataFrame(predictions)
    if frame.duplicated(["year","round","code"]).any() or not frame.probability.between(0,1).all():
        raise ValueError("Invalid predictions")
    return frame, events


def export():
    frame, events = replay()
    OUT.mkdir(parents=True, exist_ok=True)
    frame.to_csv(OUT/"predictions.csv", index=False)
    return frame, events



def instant(value):
    time = pd.Timestamp(value)
    if time.tzinfo is None:
        raise ValueError("Missing timezone")
    return time.tz_convert("UTC")


def available(prior, events, cutoff):
    # Some PRE snapshots were captured just minutes after the previous race began.
    return [(key, rows) for key, rows in prior
            if instant(events[key][0]["start_times"]["race"]) + pd.Timedelta(days=1) <= cutoff]


def snapshots(events):
    records = []
    for source, root in [("repo", Path.cwd()), ("desktop", Path.home()/"AppData/Local/RaceWorkbench")]:
        for path in sorted((root/"outputs/app_runs").glob("*/frozen/manifest.json")):
            manifest = verified_snapshot(path.parent.parent)
            context = manifest["context"]
            key = context["year"], context["round"]
            if manifest["category"] != "prospective" or key[0] not in (2024, 2025, 2026):
                continue
            event = events[key][0]
            starts = event["start_times"]
            race = instant(starts["race"])
            lock = instant(starts["sprint" if event["sprint"] else "qualifying"])
            cutoff = instant(context["data_cutoff_utc"])
            created = instant(manifest["created_at_utc"])
            if (event["name"] != context["event"] or race != instant(context["race_start_utc"])
                    or not cutoff <= created < race or not lock < race):
                raise ValueError(f"Invalid event or clock {path}")
            records.append(dict(year=key[0], round=key[1], stage=context["session"], source=source,
                                folder=path.parent, manifest=digest(path), cutoff=cutoff,
                                created=created, lock=lock, prelock=created < lock))
    return select_snapshots(records)


def select_snapshots(records):
    df = pd.DataFrame(records).sort_values(["year","round","created","source"])
    df["selected"] = ~df.duplicated(["year","round","stage"], keep="last")
    df["last_prelock"] = False
    df.loc[df[df.prelock].drop_duplicates(["year","round"], keep="last").index,"last_prelock"] = True
    return df


def supplemental(year, name):
    matches = []
    for p in Path("outputs/app_runs").glob("*/actual_results.csv"):
        job = json.loads((p.parent/"job.json").read_bytes())
        if (job.get("kind") == "score" and job.get("status") == "completed"
                and job.get("race_key") == [year, name]):
            matches.append(p)
    if not matches:
        return {}, "missing"
    path, = matches
    data = pd.read_csv(path).set_index("Driver", verify_integrity=True)
    truth = data.actual_dnf.dropna()
    if not truth.isin([True,False]).all():
        raise ValueError("Invalid supplemental labels")
    return truth.astype(float).to_dict(), "score-" + digest(path)


def paired(reference, forecast, actual):
    for code, sim in reference.items():
        if not 0 <= sim <= 1:
            raise ValueError("Invalid simulator probability")
        if code not in forecast or pd.isna(actual.get(code)):
            continue
        candidate = forecast[code][1]
        outcome = actual[code]
        if not 0 <= candidate <= 1 or outcome not in (0,1):
            raise ValueError("Invalid pair")
        yield dict(code=code, outcome=int(outcome), simulator=sim, candidate=candidate,
                   brier_sim=(sim-outcome)**2, brier_candidate=(candidate-outcome)**2)


def compare(events):
    archive = snapshots(events)
    archive.to_csv(OUT/"inventory.csv",index=False)
    ledger = []
    for snap in archive[archive.selected | archive.last_prelock].itertuples():
        key = snap.year, snap.round
        event, truth, field, prior = events[key]
        evidence = "historical_library"
        if not truth:
            truth, evidence = supplemental(snap.year, event["name"])
        history = available(prior, events, snap.cutoff)
        if len(history) < 5:
            raise ValueError("Insufficient prior weekends")
        rate = mean(row["dnf"] for _, rows in history[-5:] for row in rows if "dnf" in row)
        pred = p10.predict(field, history, key, event["sprint"])["dnf"]
        sim = pd.read_csv(snap.folder/"simulation_summary.csv").set_index("Driver",verify_integrity=True)
        pairs = list(paired(sim.dnf_chance.to_dict(), pred, truth))
        for pair in pairs:
            ledger.append(dict(rate=rate, brier_rate=(rate-pair["outcome"])**2,
                               year=snap.year, round=snap.round, stage=snap.stage, selected=snap.selected,
                               last_prelock=snap.last_prelock, prelock=snap.prelock, manifest=snap.manifest,
                               latest_history=history[-1][0][1], evidence=evidence, roster=len(sim), **pair))
    df = pd.DataFrame(ledger)
    df.to_csv(OUT/"drivers.csv", index=False)
    weeks = df.groupby(["year","round","stage","selected","prelock","last_prelock","evidence","manifest"],
                       as_index=False).agg(field_rate=("brier_rate","mean"), n=("code","size"), sim=("brier_sim","mean"),
                                           candidate=("brier_candidate","mean"), actual=("outcome","mean"),
                                           p_sim=("simulator","mean"), p_candidate=("candidate","mean"))
    weeks["delta"] = weeks.candidate - weeks.sim
    weeks["win"] = weeks.delta < 0
    weeks.to_csv(OUT/"weekends.csv",index=False)
    latest = weeks[weeks.last_prelock].assign(stage="last_prelock")
    primary = latest[latest.evidence == "historical_library"].assign(stage="last_prelock_library")
    combined = pd.concat([weeks[weeks.selected], latest, primary])
    summary = combined.groupby(["stage","prelock"]).agg(weekends=("round","size"), drivers=("n","sum"),
              field_rate=("field_rate","mean"), simulator=("sim","mean"), candidate=("candidate","mean"), delta=("delta","mean"),
              wins=("win","sum"), observed=("actual","mean"), p_sim=("p_sim","mean"),
              p_candidate=("p_candidate","mean"))
    summary.to_csv(OUT/"summary.csv")
    print(summary.to_string())


if __name__ == "__main__":
    _, events = export()
    compare(events)

