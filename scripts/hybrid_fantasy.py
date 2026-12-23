"""Walk-forward Direct/form blend and matched season replay. Offline only."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
from statistics import mean
from math import isfinite

import pandas as pd

from scripts import unified_replay as unified

YEARS = (2024, 2025, 2026)
KINDS = ('drivers', 'constructors')
# Translate the generic replay's two simulation slots back to their true names.
SLOTS = {'control': 'direct', 'direct': 'hybrid', 'form': 'form'}


def weight(history, origin):
    """Least squares slope toward Direct with six equal-mix pseudo weekends."""
    if any(t >= origin for t, _, _ in history):
        raise ValueError('Training must end before the forecast origin')
    energy = sum(d for _, d, _ in history)
    if not energy:
        return .5
    penalty = 6 * energy / len(history)
    estimate = (sum(x for _, _, x in history) + .5 * penalty) / (energy + penalty)
    return min(1., max(0., estimate))


def observe(rows):
    gap = [r['direct'] - r['form'] for r in rows]
    return (mean(x*x for x in gap),
            mean(x*(r['actual']-r['form']) for x, r in zip(gap, rows, strict=True)))


def projections(root):
    archive, sources = unified.archive(root)
    training, assets, adapter = {}, [], []
    for year in YEARS:
        data, market, source = unified.read_market(Path.cwd(), year)
        previous, old, before = unified.read_market(Path.cwd(), year-1)
        if source != sources[str(year)] or before != sources[str(year-1)]:
            raise ValueError('Market archive changed')
        prior = [unified.outcomes(previous, n, unified.active(old[n])) for n in sorted(old)]
        events = {int(e['roundNumber']): e for e in data['races']}
        for rnd, event in sorted(events.items()):
            origin = year, rnd
            item = archive.get(origin)
            field = unified.active(market[rnd])
            if not item or item['timing'] != 'timed':
                if item:
                    adapter.append({k:item[k] for k in ('year','round','event','timing')})
                prior.append(unified.outcomes(data, rnd, field))
                continue
            quote = [{k:a[k] for k in ('season','round','asset_id','asset_type','code','price')} for a in field]
            calendar = [{k:event[k] for k in ('name','sprint')}]
            past = [a for result in prior for a in result.values()]
            direct = unified.estimates(quote, past, calendar, item, arms=('direct',))['direct'][0]
            form = unified.form(quote, prior, calendar[0])[0]
            fmt = 'Sprint' if event['sprint'] else 'Standard'
            if fmt != item['format']:
                raise ValueError('Inconsistent weekend format')
            blend, pending = {}, {}
            for kind in KINDS:
                history = training.setdefault((fmt,kind), [])
                w = weight(history, origin)
                base = {a['code']:a['points'] for a in form[kind]}
                pending[kind], blend[kind] = [], []
                for a in direct[kind]:
                    code = a['code']
                    points = (1-w)*base[code] + w*a['points']
                    if not isfinite(points):
                        raise ValueError('Invalid forecast')
                    blend[kind].append(dict(a, points=points))
                    pending[kind].append(dict(year=year, round=rnd, format=fmt, kind=kind, code=code,
                                              prior_count=len(history), direct_weight=w, direct=a['points'],
                                              form=base[code], hybrid=points))
            adapter.append(dict(year=year, round=rnd, event=event['name'], timing='timed',
                                control=item['direct'], direct=blend))
            result = unified.outcomes(data, rnd, field)
            for kind, rows in pending.items():
                for row in rows:
                    row['actual'] = result[row['code']]['actual_points']
                training[fmt,kind].append((origin, *observe(rows)))
                assets.extend(rows)
            prior.append(result)
    return adapter, sources, pd.DataFrame(assets)


def run(root, output):
    forecasts, sources, assets = projections(root)
    adapter = output / 'replay_input'
    output.mkdir(parents=True, exist_ok=False)
    adapter.mkdir()
    file = adapter/'forecasts.json'
    file.write_text(json.dumps(forecasts, allow_nan=False))
    protocol = dict(activated=False, sources=sources, slots=SLOTS, forecasts=unified.digest(file),
                    inputs={str(p): unified.digest(p) for p in
                            [root/'forecasts.json', root/'protocol.json', Path(__file__), Path(unified.__file__)]})
    (adapter/'protocol.json').write_text(json.dumps(protocol, indent=2))
    assets.to_csv(output/'assets.csv', index=False)
    for model in SLOTS.values():
        assets[model] = (assets[model]-assets.actual).abs()
    weekend = assets.groupby(['year','round','format','kind'])[list(SLOTS.values())].mean()
    mae = weekend.groupby(level=['format','kind']).mean()
    mae.to_csv(output/'mae.csv')
    print(mae, flush=True)
    with ProcessPoolExecutor(3) as pool:
        rows = [row for season in pool.map(unified.replay, YEARS, [adapter]*3) for row in season]
    for row in rows:
        slot, horizon = row['policy'].split('_')
        row['policy'] = SLOTS[slot] + '_' + horizon
    frame = pd.DataFrame(rows)
    scores = frame.pivot(index=['year','round','event','timing'], columns='policy', values='net')
    if scores.isna().any().any() or frame.dropna(subset=['chip']).duplicated(['year','policy','chip']).any():
        raise ValueError('Incomplete pairs or reused chip')
    scores['vs_direct'] = scores.hybrid_3 - scores.direct_3
    scores['vs_form'] = scores.hybrid_3 - scores.form_3
    annual = scores.groupby(level='year').sum()
    scores.to_csv(output/'events.csv')
    annual.to_csv(output/'annual.csv')
    (output/'replay.json').write_text(json.dumps(dict(protocol, decisions=rows), indent=2, allow_nan=False))
    print(annual.to_string(), scores.sum(), sep='\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    run(args.root, args.output)
