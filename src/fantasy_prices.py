"""Walk-forward Fantasy price estimates using only prior scores and observed quotes."""
from math import isfinite

import numpy as np


def _features(rounds, rnd, key):
    row = rounds[rnd][key]
    price = row['price']
    constructor = row['asset_type'] == 'constructor'
    previous = [rounds.get(rnd - lag, {}).get(key) for lag in (1, 2, 3)]
    if not previous[0] or previous[0]['actual_points'] is None:
        return None
    # Missing older observations contribute the neutral points-per-million prior.
    ratios = [min(4, max(-2, a['actual_points'] / a['price'])) - 1
              if a and a['actual_points'] is not None else 0 for a in previous]
    last = price - previous[0]['price']
    older = previous[0]['price'] - previous[1]['price'] if previous[1] else 0
    expensive = float(price >= 18)
    return [1, constructor, price / 20, expensive, last, older, *ratios,
            last * expensive, ratios[0] * expensive, ratios[1] * expensive]


def projected_prices(quote, history, offset):
    """Predict price at round + offset (0–4). The current round supplies only prices and identity."""
    if not quote or type(offset) is not int or offset not in range(5):
        raise ValueError('Supply a current market and a zero to four round offset.')
    season, rnd = quote[0]['season'], quote[0]['round']
    prices = {r['code']: r['price'] for r in quote}
    if len(prices) != len(quote) or any((r['season'], r['round']) != (season, rnd) for r in quote):
        raise ValueError('Duplicate codes or mixed quote rounds.')
    rounds = {}
    for row in history:
        if (row['season'], row['round']) >= (season, rnd):
            raise ValueError('History must end before the quote.')
    for row in [r for r in history if r['season'] == season] + list(quote):
        field = rounds.setdefault(row['round'], {})
        key = row['asset_type'], row['asset_id']
        if key in field or not isfinite(row['price']) or row['price'] <= 0:
            raise ValueError('Duplicate asset identity or invalid price.')
        field[key] = row
    if not offset:
        return prices

    # Direct models avoid compounding the previous week's prediction.
    x, y = [], []
    for start in sorted(rounds):
        target = rounds.get(start + offset, {})
        for key in sorted(rounds[start].keys() & target.keys()):
            features = _features(rounds, start, key)
            if features is not None:
                x.append(features)
                y.append(target[key]['price'] - rounds[start][key]['price'])
    if len(x) < 25:
        return prices
    design = np.asarray(x, dtype=float)
    coefficients = np.linalg.solve(design.T @ design + 10 * np.eye(design.shape[1]), design.T @ y)
    for key, row in rounds[rnd].items():
        values = _features(rounds, rnd, key)
        if values is not None:
            change = float(np.clip(coefficients @ values, -0.6 * offset, 0.6 * offset))
            prices[row['code']] = max(0.1, round(row['price'] + change, 1))
    return prices
