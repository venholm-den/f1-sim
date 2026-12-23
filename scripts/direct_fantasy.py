"""Score a pre-lock direct Fantasy model on the paired practice replay."""
from collections import defaultdict
import argparse
import json
from pathlib import Path

import pandas as pd

from scripts.combined_fantasy import decide, digest, fantasy_scoring_for_season, held_plan, read_market
from scripts.fantasy_horizon_replay import active
from src.direct_fantasy import CATEGORIES, features, predict, targets

KINDS = ('drivers', 'constructors')


def field_scores(data, quote, rnd):
    raw = data['seasonResult']['raceResults'][str(rnd)]
    field = {k:{} for k in KINDS}
    for row in quote:
        kind = row['asset_type']+'s'
        raw_asset, = [item for item in raw[kind] if str(item['id']) == row['asset_id']]
        field[kind][row['code']] = targets(raw_asset, row['actual_points'])
    return field


def forecast(origin, training, history):
    key = origin['year'], origin['round']
    inputs, components, direct = {}, {}, {}
    for kind in KINDS:
        direct[kind] = []
        control = {a['code']:a for a in origin['control'][kind]}
        for asset in origin['combined'][kind]:
            code = asset['code']
            if asset['price'] != control[code]['price']:
                raise ValueError('Price mismatch')
            x = features(origin, kind, asset, control[code]['points'], history)
            points, parts = predict(key, x, training[kind], asset['points'])
            inputs[kind,code] = x
            components[kind,code] = parts
            direct[kind].append(dict(code=code, price=asset['price'], points=points))
    return direct, inputs, components


def run(output):
    folder = Path('outputs/joint_replay/r1')
    path = folder/'forecasts.json'
    if digest(path) != json.loads((folder/'protocol.json').read_text())['forecasts']:
        raise ValueError('Forecast checksum mismatch')
    origins = json.loads(path.read_text())
    lookup = {(o['year'], o['round']):o for o in origins}
    if len(lookup) != len(origins):
        raise ValueError('Duplicate origins')
    training = defaultdict(lambda: defaultdict(list))
    history, rows, decisions, sources = [], [], [], {}
    for year in range(2023, 2027):
        data, market, sources[year] = read_market(Path.cwd(), year)
        for rnd in sorted(market):
            key = year, rnd
            quote = active(market[rnd])
            origin = lookup.get(key)
            if origin:
                if origin['event'] != quote[0]['event']:
                    raise ValueError('Event mismatch')
                train = training[origin['timing']]
                origin['direct'], features_at_lock, parts = forecast(origin, train, history)
                labels = {k:origin[k] for k in ('year','round','event','timing','stage','format')}
                rules = fantasy_scoring_for_season(year)['team']
                plan = held_plan(market, rnd, rules)
                for arm in ('control','combined','direct'):
                    for result in decide(origin[arm],plan,origin['stage'],rules,quote):
                        decisions.append(dict(**labels, arm=arm, **result))
            field = field_scores(data, quote, rnd)
            if origin:
                for kind in KINDS:
                    for arm in ('control','combined','direct'):
                        if {a['code'] for a in origin[arm][kind]} != set(field[kind]):
                            raise ValueError('Asset mismatch')
                        for a in origin[arm][kind]:
                            code = a['code']
                            actual = field[kind][code]
                            row = dict(**labels, kind=kind, arm=arm, code=code, projected=a['points'],
                                       actual=actual.sum(), absolute_error=abs(a['points']-actual.sum()))
                            if arm == 'direct':
                                train[kind].append((key, features_at_lock[kind,code], actual))
                                if parts[kind,code] is not None:
                                    row.update(dict(zip(CATEGORIES,parts[kind,code])))
                            rows.append(row)
            history.append((key,quote[0]['event'],field))
    if any('direct' not in o for o in origins):
        raise ValueError('Incomplete cohort')
    output.mkdir(parents=True, exist_ok=False)
    forecasts = output/'forecasts.json'
    forecasts.write_text(json.dumps(origins, indent=2, allow_nan=False))
    scores = pd.DataFrame(decisions)
    assets = pd.DataFrame(rows)
    scores.to_csv(output/'decisions.csv',index=False)
    assets.to_csv(output/'assets.csv',index=False)
    group = ['timing','format','arm']
    mae = assets.groupby(group+['kind','year','round']).absolute_error.mean().groupby(level=group+['kind']).mean()
    result = scores.groupby(group+['policy']).agg(n=('net','size'), net=('net','mean'), vs_keep=('vs_keep','mean'))
    result.to_csv(output/'summary.csv')
    mae.to_csv(output/'mae.csv')
    print(mae.loc['timed'].round(2))
    print(result.loc['timed'].round(2))
    files = [Path(__file__),Path('src/direct_fantasy.py'), Path('scripts/combined_fantasy.py'),path]
    protocol = dict(activated=False,sources=sources,forecasts=digest(forecasts),
                    hashes={str(p):digest(p) for p in files})
    (output/'protocol.json').write_text(json.dumps(protocol,indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    run(parser.parse_args().output)

