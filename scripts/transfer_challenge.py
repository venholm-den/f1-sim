"""Offline variant screen for ordinary transfers with adaptive dynamic chips."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from scripts import hybrid_dynamic as engine
from scripts.audit_fantasy_2026 import audit
from scripts.dynamic_sensitivity import ADAPTIVE, PIN

CONTROL = Path('outputs/dynamic_sensitivity/r1/replay.json')
CHECKSUM = '1f3b601dde27931e90cf318d732f53ce77c0c6982ea0c32dbe8d72efbc67dead'
POLICIES = ('dynamic', 'adaptive_opening_3', 'transfer_one', 'transfer_two',
            'transfer_boost', 'transfer_mean', 'transfer_cost', 'transfer_hold')
BASE_CHOOSE = engine.choose
BASE_SELECT = engine.h.select


def select(policy, paths, models, opening):
    if not opening:
        raise ValueError('Opening comparison required')
    if policy in ('transfer_boost', 'transfer_hold'):
        week = models['equal'][0]
        points = {a['code']: a['points'] for a in week['drivers']}
        for name, path in paths.items():
            if policy == 'transfer_hold' and name != 'keep':
                continue
            step = path[0]
            old = step['boost']
            eligible = sorted(set(step['assets']) & points.keys())
            boost = max(eligible, key=lambda c: (points[c], c == old))
            # Report projected points under the arm proposing this roster.
            arm = models['equal' if name == 'keep' else name][0]
            values = {a['code']: a['points'] for a in arm['drivers']}
            step['expected_points'] = round(step['expected_points'] + values[boost] - values[old], 2)
            step['boost'] = boost
    winner, gains = BASE_SELECT(paths, models, opening)
    if policy == 'transfer_mean':
        winner = max(paths, key=lambda p: sum(gains[p].values()))
    if policy == 'transfer_cost':
        winner = max(paths, key=lambda p: min(gains[p].values()) - 2 * len(paths[p][0]['transfers_in']))
    return winner, gains


def choose(policy, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner=None):
    if planner is not None:
        raise ValueError('Requires the original dynamic calendar')
    width = {'transfer_one': 1, 'transfer_two': 2}.get(policy, 3)
    if models and width != 3:
        models = {arm: weeks[:width] for arm, weeks in models.items()}
    name = 'dynamic' if policy == 'dynamic' else 'opening_3'
    with patch.object(engine.h, 'select', partial(select, policy)):
        return BASE_CHOOSE(name, state, boost, quote, prior, events, rnd, last, models, reference, rules)


def replay(year):
    # Keep the published replay intact. Each worker has a private interpreter.
    rows = engine.replay(year, archive=ADAPTIVE, chooser=choose, planners=dict.fromkeys(POLICIES))
    if year == 2026:
        for name in POLICIES:
            audit([r for r in rows if r['policy'] == name])
    return rows


def run(output):
    files = [CONTROL, ADAPTIVE/'forecasts.json', ADAPTIVE/'protocol.json', Path(__file__),
             Path(engine.__file__), Path(engine.h.__file__), Path(engine.u.__file__), Path(engine.d.__file__)]
    hashes = {str(p): engine.u.digest(p) for p in files}
    if hashes[str(CONTROL)] != CHECKSUM or hashes[str(ADAPTIVE/'forecasts.json')] != PIN:
        raise ValueError('Reference changed')
    with ProcessPoolExecutor(3) as pool:
        rows = [r for year in pool.map(replay, (2026, 2024, 2025)) for r in year]
    controls = {(r['policy'], r['year'], r['round']): r
                for r in json.loads(CONTROL.read_bytes())['decisions']
                if r['policy'] in POLICIES[:2]}
    observed = {(r['policy'], r['year'], r['round']): r for r in rows if r['policy'] in POLICIES[:2]}
    if controls != observed:
        raise ValueError('Benchmark drift')
    df = pd.DataFrame(rows)
    scores = df.pivot(index=['year', 'round', 'event', 'timing'], columns='policy', values='net')
    if (scores.shape != (71, len(POLICIES)) or scores.isna().any().any()
            or df.dropna(subset=['chip']).duplicated(['year', 'policy', 'chip']).any()):
        raise ValueError('Incomplete replay or chip reuse')
    output.mkdir(parents=True, exist_ok=False)
    scores.to_csv(output/'events.csv')
    annual = scores.groupby(level='year').sum()
    annual.to_csv(output/'annual.csv')
    (output/'replay.json').write_text(json.dumps(dict(activated=False, hashes=hashes,
                                                      decisions=rows), allow_nan=False, indent=2))
    print(annual.T.to_string())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    run(parser.parse_args().output)
