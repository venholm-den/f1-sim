"""Offline evaluation of same-season price forecasts with distinct forecast origins."""
import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

from scripts.fantasy_horizon_replay import active, read_market
from src.fantasy_prices import projected_prices


def momentum(quote, history, offset):
    recent = {(a['round'], a['asset_type'], a['asset_id']): a['price'] for a in history}
    prices = {}
    for a in quote:
        price = a['price']
        for lag in (3, 2, 1):
            prior = recent.get((a['round'] - lag, a['asset_type'], a['asset_id']))
            if prior is not None:
                drift = max(-0.3, min(0.3, (price - prior) / (2 * lag)))
                price = round(price + offset * drift, 1)
                break
        prices[a['code']] = price
    return prices


def observations(market):
    history = []
    for rnd in sorted(market):
        quote = active(market[rnd])
        if rnd >= 4:
            for offset in range(1, 5):
                if rnd + offset not in market:
                    continue
                fitted = projected_prices(quote, history, offset)
                trend = momentum(quote, history, offset)
                actual = {(a['asset_type'], a['asset_id']): a['price'] for a in active(market[rnd + offset])}
                for a in quote:
                    code = a['code']
                    target = actual.get((a['asset_type'], a['asset_id']))
                    yield dict(year=a['season'], origin=rnd, offset=offset, code=code, actual=target,
                               flat=a['price'], trend=trend[code], fitted=fitted[code])
        history.extend(quote)


def run(output):
    rows, sources = [], {}
    for year in (2024, 2025, 2026):
        _, market, sources[year] = read_market(Path.cwd(), year)
        rows.extend(observations(market))
    frame = pd.DataFrame(rows)
    errors = frame[['flat', 'trend', 'fitted']].sub(frame.actual, axis=0).abs()
    by_week = errors.groupby([frame.year, frame.origin, frame.offset]).mean()
    summary = by_week.groupby(['year', 'offset']).mean()
    output.mkdir(parents=True, exist_ok=False)
    frame.to_csv(output / 'predictions.csv', index=False)
    summary.to_csv(output / 'mae.csv')
    files = [Path(__file__), Path('src/fantasy_prices.py'), Path('scripts/fantasy_horizon_replay.py')]
    manifest = dict(activated=False, sources=sources, unmatched=int(frame.actual.isna().sum()),
                    code={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files})
    (output / 'protocol.json').write_text(json.dumps(manifest, indent=2), encoding='utf8')
    print(summary.round(3))
    print(by_week.groupby('offset').mean().round(3))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    run(parser.parse_args().output)
