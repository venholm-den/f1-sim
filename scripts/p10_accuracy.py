"""Paired pre-weekend forecasting screen with rolling, past-only inputs."""
import json
from hashlib import sha256
from math import isfinite
from pathlib import Path
from statistics import mean

import pandas as pd

from scripts.phase8 import engine, eb55
from src.result_status import retirement_outcome
from src.retirement_evidence import apply_outcome_evidence

TARGETS = ("qualifying", "finish", "dnf", "constructor")


def retirements(year, number, event):
    root = Path.home() / "AppData/Local/RaceWorkbench/data/historical_library" / str(year)
    paths = list(root.glob(f"detailed/{number:02d}_*_R/session.json"))
    if not paths:
        return {}
    path, = paths
    item = json.loads(path.read_bytes())
    if (item["year"], item["round"], item["event"], item["session"], item["status"]) != (
            year, number, event, "R", "complete"):
        raise ValueError(f"Race metadata mismatch {year} {number} {event} {item['event']}")
    (name, info), = [(n, f) for n, f in item["files"].items() if f["table"] == "results"]
    table = (path.parent / name).resolve()
    if not table.is_relative_to(path.parent.resolve()) or sha256(table.read_bytes()).hexdigest() != info["sha256"]:
        raise ValueError("Invalid results archive")
    results = apply_outcome_evidence(pd.read_csv(table), item)
    if results.Abbreviation.duplicated().any():
        raise ValueError("Duplicate result")
    return {r.Abbreviation: retirement_outcome(r) for r in results.itertuples()}


def predict(field, prior, stamp, sprint):
    stamps = [t for t, _ in prior]
    if stamps != sorted(set(stamps)) or any(t >= stamp for t in stamps):
        raise ValueError("History must be strictly earlier and chronological")
    recent = [a for _, rows in prior[-5:] for a in rows]
    drivers = [a for a in field if a["asset_type"] == "driver"]
    size = len(drivers)
    rank = pd.Series({a["code"]:a["price"] for a in drivers}).rank(ascending=False)
    pred = {k:{} for k in TARGETS}
    def values(key, code=None, team=None):
        return [a[key] for a in recent if a.get(key) is not None
                and (code is None or a["code"] == code) and (team is None or a["team"] == team)]
    for a in field:
        code = a["code"]
        if a["asset_type"] == "constructor":
            samples = values("constructor", code)
            raw = mean(samples or values("constructor"))
            adjusted = (sum(samples) + 2*a["price"]) / (len(samples)+2)
            scale = 1.25 if sprint else 1.
            pred["constructor"][code] = (raw*scale, adjusted*scale)
            continue
        for key in ("qualifying","finish","dnf"):
            own = values(key, code)
            team = values(key, team=a["team"])
            pool = values(key)
            center = mean(pool)
            if key == "dnf":
                raw = mean(own) if own else center
                adjusted = (sum(own) + sum(team) + 24*center) / (len(own)+len(team)+24)
            else:
                raw = mean(own) if own else (size+1)/2
                adjusted = (sum(own) + sum(team)/2 + 3*rank[code]) / (len(own)+len(team)/2+3)
            pred[key][code] = (raw, adjusted)
    return pred


def settle(drivers, market, statuses):
    rows = []
    for a in market:
        code = a["code"]
        row = dict(code=code,team=a["team"])
        if a["asset_type"] == "constructor":
            row["constructor"] = a["actual_points"] - (a["sprint_points"] or 0)
            row["weekend"] = a["actual_points"]
        else:
            driver = drivers[a["asset_id"]]
            for target, key in [("qualifying","qualifyingPosition"),("finish","racePosition")]:
                value = str(driver.get(key))
                if value.isdigit() and int(value) > 0:
                    row[target] = int(value)
            if code in statuses and isfinite(statuses[code]):
                row["dnf"] = statuses[code]
        rows.append(row)
    return rows


def evaluate():
    prior, output = [], []
    _, pins = engine.u.archive(eb55.ADAPTIVE)
    for year, count in [(2023,22),(2024,24),(2025,24),(2026,23)]:
        raw, markets, pin = engine.d.read_market(Path.cwd(), year)
        if pin != pins[str(year)] or len(raw["races"]) != count:
            raise ValueError("Market drift")
        for n, event in enumerate(raw["races"],1):
            market_round = int(event["roundNumber"])
            if market_round != (n+1 if year == 2023 and n >= 6 else n):
                raise ValueError("Unexpected round order")
            if year == 2023 and n <= count-5:
                continue
            market = engine.d.active(markets[market_round])
            field = [{k:a[k] for k in ("code","asset_type","price","team")} for a in market]
            if year >= 2024:
                pred = predict(field, prior, (year,n), event["sprint"])
            drivers = {a["id"]:a for a in raw["seasonResult"]["raceResults"][str(market_round)]["drivers"]}
            rows = settle(drivers, market, retirements(year,n,event["name"]))
            prior.append(((year,n), rows))
            if year < 2024:
                continue
            for target in TARGETS:
                key = "weekend" if target == "constructor" else target
                actual = {a["code"]:a[key] for a in rows if key in a}
                def loss(index):
                    return mean(abs(pred[target][c][index]-v)**(2 if target=="dnf" else 1)
                                for c,v in actual.items()) if actual else None
                baseline, challenger = loss(0), loss(1)
                output.append(dict(year=year, round=n, event=event["name"],target=target,n=len(actual),
                                   baseline=baseline,challenger=challenger,
                                   delta=challenger-baseline if actual else None))
    return pd.DataFrame(output)


def report(frame, folder):
    lines = ["# Phase 10 historical accuracy", "",
             "Paired pre-weekend screen on 24, 24 and 23 chronological rounds. Each scored weekend receives equal weight. Lower loss is better. The reference is a simple form baseline. This comparison cannot establish a gain over the deployed simulator.", "",
             "| Season | Target | Rounds | Assets scored | Reference | Challenger | Change |",
             "|---|---|---:|---:|---:|---:|---:|"]
    for year in (2024,2025,2026,"All"):
        season = frame if year == "All" else frame[frame.year == year]
        for key in TARGETS:
            group = season[(season.target == key) & (season.n > 0)]
            lines.append(f"| {year} | {key} | {len(group)} | {group.n.sum()} | {group.baseline.mean():.5f} "
                         f"| {group.challenger.mean():.5f} | {group.delta.mean():+.5f} |")
    lines += ["", "## Scope", "",
              "- Baselines use five prior weekends, seeded by the last five 2023 races. The 2023 Fantasy feed skips gameweek 6. Race identity is matched to race sequence and event name. All predictions precede adding that event to history.",
              "- Position MAE covers positive numeric Fantasy archive classifications only. The reference uses recent driver means or field midpoint. The challenger pools recent driver and current team results, adding three observations at current driver price rank. These are expected positions rather than unique finishing orders.",
              "- DNF Brier uses checksum-verified RaceWorkbench race results and project retirement labels including verified corrections. DNS, disqualifications and unknown labels are omitted. Mexico and Abu Dhabi 2026 have no matching archived race result. Their DNF losses are empty. Compare driver rate with pooling driver and team observations and 24 field-rate pseudo-observations. Driver starts can contribute to both terms.",
              "- Constructor Fantasy MAE uses prior non-sprint points with a 1.25 sprint multiplier. The challenger adds two observations at the archived price in millions.",
              "- Current driver availability, team, price and sprint status are reconstructed inputs. Historical lock availability is unproved. Magnitudes use the pinned Fantasy archive and local historical library. No deployment or prospective validation. Qualifying and constructor accuracy worsened in 2025. Constructor accuracy also worsened in 2024."]
    folder.mkdir(exist_ok=True, parents=True)
    frame.to_csv(folder / "accuracy.csv", index=False)
    (folder / "accuracy.md").write_text("\n".join(lines) + "\n", encoding="utf8")


if __name__ == "__main__":
    report(evaluate(), Path("outputs/phase10"))
