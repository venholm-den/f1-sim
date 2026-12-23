"""Prequential Direct/form blend on the existing timed-only archive."""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from functools import partial
import json
from pathlib import Path

import pandas as pd

from scripts import hybrid_dynamic as engine
from scripts.audit_fantasy_2026 import audit
from scripts.dynamic_sensitivity import ADAPTIVE, PIN
from scripts.fix_challenge import threshold

BASE = Path('outputs/fix_challenge/r2/replay.json')
ASSETS = ADAPTIVE.parent/'assets.csv'
PINS = {BASE: '5bca8a168938b83ee011e279bd37c10825af59459f8e0f0aaa22f1a1fa355e2b',
        ASSETS: 'dec0f3593942c1bed491cc7ad498dca00dd0d3002adae2abc0a614ef671e4778',
        ADAPTIVE/'forecasts.json': PIN}
POLICIES = ('weight_control', 'weight_recent', 'weight_venue', 'weight_asset', 'weight_joint')


def estimate(history, origin, event, code, policy):
    """Shrink both a format-level slope and individual slopes toward neutral."""
    energy = numerator = local_energy = local_num = 0.
    for index, (when, venue, moments) in enumerate(reversed(history)):
        if when >= origin:
            raise ValueError('Training overlaps forecast')
        scale = 1.
        if policy in ('weight_recent', 'weight_joint'):
            scale *= .5 ** (index / 6)
        if policy in ('weight_venue', 'weight_joint') and venue == event:
            scale *= 3.
        energy += scale * sum(d for d, _ in moments.values()) / len(moments)
        numerator += scale * sum(x for _, x in moments.values()) / len(moments)
        d, x = moments.get(code, (0., 0.))
        local_energy += scale * d
        local_num += scale * x
    if not energy:
        return .5
    prior = 6 * energy / len(history)
    weight = (numerator + .5 * prior) / (energy + prior)
    if policy in ('weight_asset', 'weight_joint'):
        weight = (local_num + prior * weight) / (local_energy + prior)
    return min(1., max(0., weight))


def train():
    evidence, _ = engine.u.archive(ADAPTIVE)
    history = defaultdict(list)
    weights = {}
    for (year, rnd, kind), frame in pd.read_csv(ASSETS).groupby(['year', 'round', 'kind']):
        origin = int(year), int(rnd)
        item = evidence[origin]
        if item['timing'] != 'timed':
            raise ValueError('Unverified forecast')
        data = history[frame['format'].iloc[0], kind]
        for code in frame.code:
            for policy in POLICIES[1:]:
                weights[policy, *origin, kind, code] = estimate(data, origin, item['event'], code, policy)
        moments = {}
        for row in frame.itertuples():
            gap = row.direct - row.form
            moments[row.code] = gap**2, gap * (row.actual - row.form)
        data.append((origin, item['event'], moments))
    return weights


def choose(year, weights, policy, state, boost, quote, prior, events, rnd, last, models,
           reference, rules, *, planner=None):
    if models and policy != 'weight_control':
        models = deepcopy(models)
        for kind in ('drivers', 'constructors'):
            direct, form = [{a['code']: a['points'] for a in models[m][0][kind]}
                            for m in ('direct', 'form')]
            for asset in models['equal'][0][kind]:
                code = asset['code']
                w = weights[policy, year, rnd, kind, code]
                asset['points'] = (1-w)*form[code] + w*direct[code]
    return engine.choose('opening_3', state, boost, quote, prior, events, rnd, last, models,
                         reference, rules, planner=planner)


def season(weights, year):
    return engine.replay(year, archive=ADAPTIVE, planners=dict.fromkeys(POLICIES),
                         chooser=partial(choose, year, weights),
                         fix_threshold=lambda p, h, n: threshold('fix_buffer', h, n))


def run(output):
    if any(engine.u.digest(path) != pin for path, pin in PINS.items()):
        raise ValueError('Input archive changed')
    weights = train()
    with ProcessPoolExecutor(3) as pool:
        rows = [r for part in pool.map(partial(season, weights), (2026, 2025, 2024)) for r in part]
    base = [dict(r, policy='weight_control') for r in json.loads(BASE.read_bytes())['decisions']
            if r['policy'] == 'fix_buffer']
    if base != [r for r in rows if r['policy'] == 'weight_control']:
        raise ValueError('Control mismatch')
    scores = pd.DataFrame(rows).pivot(index=['year','round','event','timing'], columns='policy', values='net')
    if scores.shape != (71, len(POLICIES)) or scores.isna().any().any():
        raise ValueError('Incomplete season')
    for p in POLICIES:
        audit([r for r in rows if r['policy']==p and r['year']==2026])
    annual = scores.groupby(level='year').sum()
    print(annual.T)
    output.mkdir(parents=True, exist_ok=False)
    annual.to_csv(output/'annual.csv')
    scores.to_csv(output/'events.csv')
    pd.DataFrame([(*k,v) for k,v in weights.items()],
                 columns=['policy','year','round','kind','code','direct_weight']).to_csv(
                     output/'weights.csv', index=False)
    hashes = {str(path): engine.u.digest(path) for path in (*PINS, Path(__file__), Path(engine.__file__))}
    (output/'replay.json').write_text(json.dumps(dict(activated=False, hashes=hashes,
        decisions=rows), indent=2, allow_nan=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    run(parser.parse_args().output)
