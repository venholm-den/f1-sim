"""Expanding residual calibration on historical Fantasy driver points."""
import json
from pathlib import Path
from statistics import mean

import numpy as np
import pandas as pd

from scripts import p11_fantasy as p

OUT = Path("outputs/phase12/calibration")
BASE = Path("outputs/phase9/r2/replay.json")
PIN = "1ac44cbd1d9b461669597332cd0ea49e093fb9236174598d4aecfe0bc0b34763"


def weekends():
    engine = p.phase9.engine
    d, u = engine.d, engine.u
    if u.digest(BASE) != PIN:
        raise ValueError("Control drift")
    refs = {(r["year"], r["round"]): r for r in json.loads(BASE.read_bytes())["decisions"]
            if r["policy"] == "original__recent"}
    evidence, pins = u.archive(p.phase9.eb55.ADAPTIVE)
    weights = p.phase9.weight55.train()
    risks, practice = p.features()
    for year in (2024, 2025, 2026):
        raw, market, source = d.read_market(Path.cwd(), year)
        earlier, previous, before = d.read_market(Path.cwd(), year-1)
        if pins[str(year)] != source or pins[str(year-1)] != before:
            raise ValueError("Market drift")
        prior = [d.outcomes(earlier, n, d.active(previous[n])) for n in sorted(previous)]
        events = {int(e["roundNumber"]): e for e in raw["races"]}
        for rnd in sorted(events):
            key = year, rnd
            ref = refs[key]
            field = d.active(market[rnd])
            if ref["timing"] == "timed":
                quote = [{k:a[k] for k in ("season","round","asset_id","asset_type","code","price")} for a in field]
                calendar = [{k:events[n][k] for k in ("name","sprint")}
                            for n in range(rnd, min(rnd+3,len(events)+1))]
                plans = u.estimates(quote, [a for r in prior for a in r.values()], calendar, evidence[key], arms=u.ARMS)
                reference = u.form(quote, prior, calendar[0])
                models = dict(equal=plans["direct"], direct=plans["control"], form=[reference[0], *plans["direct"][1:]])
                week = p.phase9.challenge57.joint(models, weights, year, rnd)["equal"][0]
            else:
                week = ref["projection"]
            prediction = {a["code"]:a["points"] for a in week["drivers"]}
            if prediction.keys() != risks[key].keys():
                raise ValueError(f"Driver mismatch {key}")
            center = mean(risks[key].values())
            settled = d.outcomes(raw, rnd, field)
            yield key, [(c, 20*(center-risks[key][c]), practice[key][c], prediction[c], settled[c]["actual_points"])
                        for c in sorted(prediction)]
            prior.append(settled)


def calibrate(stream):
    # 400 unit-strength pseudo-observations at zero, about one season.
    gram = np.eye(2) * 400.
    rhs = np.zeros(2)
    previous = (0,0)
    rows = []
    for key, assets in stream:
        if key <= previous:
            raise ValueError("Out of order")
        previous = key
        x = np.array([a[1:3] for a in assets], dtype=float)
        beta = np.clip(np.linalg.solve(gram, rhs), 0, 1)
        changes = x * beta
        for (code, _, _, base, actual), (risk, practice) in zip(assets, changes, strict=True):
            rows.append(dict(year=key[0], round=key[1], code=code, risk=risk, practice=practice,
                             base=base, actual=actual, risk_weight=beta[0], practice_weight=beta[1]))
        residual = np.array([a[4]-a[3] for a in assets])
        if not np.isfinite(x).all() or not np.isfinite(residual).all():
            raise ValueError("Nonfinite input")
        gram += x.T @ x
        rhs += x.T @ residual
    return pd.DataFrame(rows)


def run():
    frame = calibrate(weekends())
    if len(frame) != 1465 or frame.duplicated(["year","round","code"]).any():
        raise ValueError("Incomplete archive")
    OUT.mkdir(parents=True, exist_ok=True)
    frame[["year","round","code","risk","practice"]].to_csv(OUT/"shifts.csv",index=False)
    frame.to_csv(OUT/"drivers.csv",index=False)
    error = frame.base-frame.actual
    errors = pd.DataFrame(dict(base=error,risk=error+frame.risk,practice=error+frame.practice,
                               combined=error+frame.risk+frame.practice)).abs()
    scores = errors.groupby([frame.year,frame["round"]]).mean()
    scores.to_csv(OUT/"mae.csv")
    print(scores.groupby(level=0).mean(), scores.mean())


if __name__ == "__main__":
    run()
