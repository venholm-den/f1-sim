"""Evaluate the fallback models on every post-opening weekend without changing timed decisions."""
import json
from pathlib import Path

import pandas as pd

from scripts import p4b_decision as old, phase6


def run():
    if phase6.engine.u.digest(phase6.BASE) != phase6.PIN:
        raise ValueError("Reference drift")
    frozen = {(r["year"], r["round"], r["policy"]): r
              for r in json.loads(phase6.BASE.read_bytes())["decisions"]}
    rows, prices = [], []
    d = phase6.engine.d
    _, pins = phase6.engine.u.archive(phase6.eb55.ADAPTIVE)
    for year in (2024, 2025, 2026):
        prior = []
        for season in [year-1, year]:
            raw, market, source = d.read_market(Path.cwd(), season)
            if source != pins[str(season)]:
                raise ValueError("Market drift")
            if season < year:
                prior = [d.outcomes(raw, n, d.active(market[n])) for n in sorted(market)]
        events = {int(e["roundNumber"]): e for e in raw["races"]}
        for rnd, event in sorted(events.items()):
            field = d.active(market[rnd])
            if rnd == 1:
                prior.append(d.outcomes(raw, rnd, field))
                continue
            quote = [{k:a[k] for k in ("season","round","asset_id","asset_type","code","price")} for a in field]
            sprint = event["sprint"]
            base = d.estimates(quote, prior, event)[0]
            form = old.cc57_form.project(old.cc57_form.PARAMS["form_own"], base, quote, prior, sprint)
            ridge = old.ridge_rank(form, quote, prior, sprint)
            forecasts = dict(local_yield=form, ridge_rank=ridge)
            for key in phase6.CONTROLS:
                ref = frozen[year, rnd, key]
                if ref["timing"] != "timed" and forecasts[key] != ref["projection"]:
                    raise ValueError(f"Forecast drift {year} {rnd} {key}")
                forecasts[key+"_pace"] = phase6.p6_forecast.adjust(dict(forecasts[key], season=year), prior, sprint)
            forecasts["equal_mean"] = phase6.phase5.blend(form, ridge, [], False)
            # A one-week horizon makes the utility increment equal to expected price change.
            growth = phase6.p6_value.adjust(dict(ridge, season=year), prior, sprint, 2)
            settled = d.outcomes(raw, rnd, field)
            if rnd < len(events):
                for kind in ("drivers", "constructors"):
                    for asset, target in zip(ridge[kind], growth[kind], strict=True):
                        c = asset["code"]
                        move = settled[c]["price_change"]
                        if move is None:
                            continue
                        predicted = target["points"] - asset["points"]
                        prices.append(dict(year=year, round=rnd, market=kind, code=c,
                                           timing=ref["timing"], expected=predicted, actual=move,
                                           error=abs(predicted-move), flat_error=abs(move)))
            for key, week in forecasts.items():
                for kind in ("drivers", "constructors"):
                    f = pd.Series({a["code"]:a["points"] for a in week[kind]})
                    y = pd.Series({c:settled[c]["actual_points"] for c in f.index})
                    if f.isna().any() or y.isna().any():
                        raise ValueError("Incomplete market")
                    rows.append(dict(year=year, round=rnd, timing=ref["timing"], policy=key, market=kind,
                                     mae=(f-y).abs().mean(), rho=f.rank().corr(y.rank())))
            prior.append(settled)
    frame = pd.DataFrame(rows)
    if len(frame) != 680:
        raise ValueError("Incomplete shadow coverage")
    moves = pd.DataFrame(prices)
    moves.to_csv("outputs/phase6/prices.csv", index=False)
    print(moves.groupby(["year","market"])[["error","flat_error"]].mean().round(4))
    frame.to_csv("outputs/phase6/shadow.csv", index=False)
    print(frame.groupby(["policy","market"])[["mae","rho"]].mean().round(4))


if __name__ == "__main__":
    run()
