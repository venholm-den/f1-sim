"""Offline Sprint Fantasy form blend and paired transfer attribution."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.combined_fantasy import (
    DRAFT, KEEP, decide, digest, fantasy_scoring_for_season, held_plan, read_market,
)
from scripts.fantasy_horizon_replay import active, forecast

SOURCE = Path('outputs/direct_fantasy/r1')
SEED = 20261218


def specialist(origin, quote, history):
    """Shrink direct forecasts one third toward separately estimated Sprint and GP form."""
    key = origin['year'], origin['round']
    if (origin['format'] != 'Sprint' or origin['stage'] not in ('SQ', 'FP1')
            or origin['timing'] not in ('timed', 'stage_only') or not origin['cutoff_proxy']):
        raise ValueError('Invalid Sprint origin')
    if not quote or any((r['season'], r['round']) != key or r['event'] != origin['event']
                        for r in quote):
        raise ValueError('Mismatched market')
    inputs = [{k: r[k] for k in ('season', 'round', 'asset_id', 'asset_type', 'price', 'code')}
              for r in quote]
    week, = forecast(inputs, history, [dict(name=origin['event'], sprint=True)])
    pool = {}
    for kind, assets in origin['direct'].items():
        prior = {a['code']: a for a in week[kind]}
        if len(prior) != len(week[kind]) or len(prior) != len(assets) or set(prior) != {
                a['code'] for a in assets}:
            raise ValueError('Asset mismatch')
        pool[kind] = []
        for asset in assets:
            form = prior[asset['code']]
            if form['price'] != asset['price']:
                raise ValueError('Price mismatch')
            pool[kind].append(dict(asset, points=(2 * asset['points'] + form['points']) / 3))
    return pool


def attribute(pick, keep, scores, multiplier):
    """Count every changed holding once, then the extra boost share and signed fee."""
    changes = []
    for code in sorted(set(pick['assets']) | set(keep['assets'])):
        units = int(code in pick['assets']) - int(code in keep['assets'])
        extra = (multiplier - 1) * (int(code == pick['boost']) - int(code == keep['boost']))
        if not units and not extra:
            continue
        asset = scores[code]
        points = asset['actual_points']
        changes.append(dict(code=code, kind=asset['asset_type'], units=units, extra=extra,
                            selection=units * points, boost_delta=extra * points,
                            sprint=(units + extra) * asset['sprint_points'],
                            expected_selection=units * asset['projected'],
                            expected_boost=extra * asset['projected']))
    totals = {k: sum(c[k] for c in changes)
              for k in ('selection', 'boost_delta', 'sprint', 'expected_selection', 'expected_boost')}
    for kind in ('driver', 'constructor'):
        totals[kind] = sum(c['selection'] for c in changes if c['kind'] == kind)
    gain = totals['selection'] + totals['boost_delta'] + pick['penalty']
    if gain != pick['net'] - keep['net']:
        raise ValueError('Transfer attribution failed')
    return totals, changes


def summarize(decisions):
    rows = []
    for (timing, arm, policy), group in decisions.groupby(['timing', 'arm', 'policy']):
        n = len(group)
        idx = np.random.default_rng(SEED).integers(n, size=(10000, n))
        row = dict(timing=timing, arm=arm, policy=policy, n=n, net=group.net.mean())
        for metric in ('vs_direct', 'vs_keep'):
            if group[metric].isna().all():
                continue
            values = group[metric].to_numpy(float)
            row[metric] = values.mean()
            row[metric+'_wins'] = int((values > 0).sum())
            row[metric+'_lo'], row[metric+'_hi'] = np.quantile(values[idx].mean(axis=1), [.025, .975])
        for col in ('driver', 'constructor', 'selection', 'boost_delta', 'penalty',
                    'sprint', 'expected_selection', 'expected_boost'):
            row[col] = group[col].mean()
        rows.append(row)
    return pd.DataFrame(rows)


def run(output):
    path = SOURCE/'forecasts.json'
    protocol = json.loads((SOURCE/'protocol.json').read_text())
    if digest(path) != protocol['forecasts']:
        raise ValueError('Direct forecast checksum mismatch')
    origins = [o for o in json.loads(path.read_text()) if o['format'] == 'Sprint']
    lookup = {(o['year'], o['round']): o for o in origins}
    if not origins or len(lookup) != len(origins):
        raise ValueError('Missing or duplicate Sprint origins')
    history, decisions, changes, assets = [], [], [], []
    for year in range(2023, 2027):
        _, market, source = read_market(Path.cwd(), year)
        if source != protocol['sources'][str(year)]:
            raise ValueError('Market source mismatch')
        rules = fantasy_scoring_for_season(year)['team']
        for rnd in sorted(market):
            quote = active(market[rnd])
            origin = lookup.pop((year, rnd), None)
            if origin:
                labels = {k: origin[k] for k in ('year', 'round', 'event', 'timing', 'stage')}
                plan = held_plan(market, rnd, rules)
                challenger = specialist(origin, quote, history)
                direct = {}
                for arm, pool in [('direct', origin['direct']), ('specialist', challenger)]:
                    meta = dict(labels, arm=arm)
                    picks = list(decide(pool, plan, origin['stage'], rules, quote))
                    keep, = [p for p in picks if p['policy'] == KEEP]
                    projections = {a['code']: a['points'] for field in pool.values() for a in field}
                    scores = {r['code']: dict(r, projected=projections[r['code']]) for r in quote}
                    for code, r in scores.items():
                        assets.append(dict(meta, code=code, kind=r['asset_type'], projected=r['projected'],
                                           actual=r['actual_points'], error=abs(r['actual_points']-r['projected'])))
                    for pick in picks:
                        policy = pick['policy']
                        if arm == 'direct':
                            direct[policy] = pick['net']
                        elif policy == KEEP and direct[KEEP] != pick['net']:
                            raise ValueError('Different Keep scores')
                        row = dict(meta, **pick, vs_direct=pick['net'] - direct[policy])
                        if policy != DRAFT:
                            totals, detail = attribute(pick, keep, scores, rules['boost_multiplier'])
                            row.update(totals)
                            changes.extend(dict(meta, policy=policy, **c) for c in detail)
                        decisions.append(row)
            history.extend(quote)
    if lookup:
        raise ValueError('Incomplete Sprint replay')
    frame = pd.DataFrame(decisions)
    baseline = pd.read_csv(SOURCE/'decisions.csv')
    keys = ['year', 'round', 'policy']
    expected = baseline.query("format == 'Sprint' and arm == 'direct'").set_index(keys).net.sort_index()
    actual = frame.query("arm == 'direct'").set_index(keys).net.sort_index()
    pd.testing.assert_series_equal(actual, expected)
    summary = summarize(frame)
    field = pd.DataFrame(assets)
    group = ['timing', 'arm', 'kind']
    mae = field.groupby(group + ['year', 'round']).error.mean().groupby(level=group).mean()
    output.mkdir(parents=True, exist_ok=False)
    for name, data in [('decisions', frame), ('changes', pd.DataFrame(changes)), ('assets', field),
                       ('summary', summary), ('mae', mae.reset_index(name='mae'))]:
        data.to_csv(output/f'{name}.csv', index=False)
    files = [path, SOURCE/'decisions.csv', Path(__file__), Path('scripts/fantasy_horizon_replay.py'),
             Path('scripts/combined_fantasy.py'), Path('scripts/expanded_history.py')]
    record = dict(activated=False, seed=SEED, sources=protocol['sources'],
                  hashes={str(f): digest(f) for f in files})
    (output/'protocol.json').write_text(json.dumps(record, indent=2))
    print(mae.round(2))
    print(summary.round(2).to_string(index=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    run(parser.parse_args().output)
