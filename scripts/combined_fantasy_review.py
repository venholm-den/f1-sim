"""Check reconstructed controls and summarise paired model effects by weekend."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.combined_fantasy import DRAFT, KEEP, POLICIES, SEEDS, load_runs

KEY = ['year', 'round', 'event', 'timing', 'format', 'stage', 'policy']
ARMS = {'control', 'retirement', 'recent_q', 'combined'}


def pair(rows):
    keys = KEY + ['seed']
    if (rows.duplicated(keys + ['arm']).any()
            or not rows.groupby(keys).arm.agg(set).map(lambda x: x == ARMS).all()
            or not rows.groupby(KEY).seed.agg(set).map(lambda x: x == set(SEEDS)).all()
            or not rows.groupby(['year', 'round']).policy.agg(set).map(lambda x: x == set(POLICIES)).all()):
        raise ValueError('Incomplete or duplicate paired comparison')
    base = rows[rows.arm == 'control'][keys + ['net', 'assets', 'boost']]
    paired = rows.merge(base, on=keys, suffixes=('', '_base'), validate='many_to_one')
    paired['delta'] = paired.net - paired.net_base
    paired['changed'] = paired.assets.ne(paired.assets_base) | paired.boost.ne(paired.boost_base)
    if paired.loc[paired.policy == KEEP, 'changed'].any() or paired.loc[~paired.changed, 'delta'].ne(0).any():
        raise ValueError('Inconsistent scoring or changed held team')
    return paired.groupby(KEY + ['arm'], as_index=False)[['net','delta','changed','vs_keep']].mean()


def validate(rows, root):
    cohort, runs, hashes = load_runs(Path('outputs/expanded_history'))
    if json.loads((root/'protocol.json').read_text())['cohort'] != {str(k):v for k,v in hashes.items()}:
        raise ValueError('Different input hashes')
    control = rows[rows.arm.eq('control')].set_index(['year','round','seed','policy'])
    if len(control) != len(cohort)*len(SEEDS)*len(POLICIES):
        raise ValueError('Unexpected control count')
    for event, *sets in zip(cohort, *runs, strict=True):
        for seed, lineups in zip(SEEDS, sets, strict=True):
            for row in lineups:
                if row['policy'] not in POLICIES:
                    continue
                key = event['year'], event['round'], seed, row['policy']
                check = control.loc[key]
                if (check.assets != str(sorted(row['assets'])) or check.boost != row['boost']
                        or check.net != row['points'] or check.projected != row['projected']):
                    raise ValueError(f'Control reproduction failed {key}')


def summarize(events, keys):
    rng = np.random.default_rng(20261216)
    result = []
    for key, frame in events.groupby(keys):
        low, high = np.quantile(rng.choice(frame.delta, (10000,len(frame))).mean(axis=1), [.025,.975])
        result.append(dict(**dict(zip(keys,key)), weekends=len(frame), net=frame.net.mean(),
                           vs_keep=frame.vs_keep.mean(), delta=frame.delta.mean(), low=low, high=high,
                           wins=(frame.delta>0).sum(), losses=(frame.delta<0).sum(),
                           changed_share=frame.changed.mean()))
    return pd.DataFrame(result)


def review(root):
    rows = pd.read_csv(root/'decisions.csv')
    events = pair(rows)
    validate(rows, root)
    events.to_csv(root/'events.csv', index=False, mode='x')
    keys = ['timing', 'format', 'policy', 'arm']
    summarize(events, keys).to_csv(root/'summary.csv', index=False, mode='x')
    summarize(events, ['year'] + keys).to_csv(root/'annual.csv', index=False, mode='x')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    review(parser.parse_args().root)