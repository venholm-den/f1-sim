"""Reconcile the dynamic replay families and export audited 2026 rosters."""
import argparse
import json
from pathlib import Path

import pandas as pd

from scripts.audit_fantasy_2026 import audit
from scripts.dynamic_sensitivity import label


def decisions(folder):
    return json.loads((folder / 'replay.json').read_bytes())['decisions']


def compare(sensitivity, guard, primary):
    rows = decisions(sensitivity)
    index = {(r['year'], r['round'], r['policy']): r for r in rows}
    for r in decisions(primary):
        name = label(r['policy'], 'fixed', 3)
        if index[r['year'], r['round'], name] != dict(r, policy=name):
            raise ValueError('Primary run changed')
    for r in decisions(guard):
        if r['policy'] != 'dynamic':
            rows.append(r)
            continue
        other = index[r['year'], r['round'], 'dynamic']
        if any(other[k] != r[k] for k in ('start', 'lineup', 'chip', 'net', 'end')):
            raise ValueError('Control mismatch')

    scores = pd.DataFrame(rows).pivot(index=['year', 'round', 'event', 'timing'],
                                      columns='policy', values='net')
    if scores.shape != (71, 16) or scores.isna().any().any():
        raise ValueError('Incomplete comparison')
    annual = scores.groupby(level='year').sum().T.astype(int)
    annual['total'] = annual.sum(axis=1)
    annual['margin'] = annual[2026] - annual.at['dynamic', 2026]
    annual = annual.sort_values(2026, ascending=False)
    ledger = []
    for name in annual.index:
        path = [r for r in rows if r['year'] == 2026 and r['policy'] == name]
        for r, entry in zip(path, audit(path), strict=True):
            team = r['lineup']
            ledger.append(dict(policy=name, timing=r['timing'], **entry,
                               drivers=' '.join(team['drivers']),
                               constructors=' '.join(team['constructors']),
                               boost=team['boost'], triple=team['triple'],
                               fix=json.dumps(r['fix']) if r['fix'] else '',
                               bank=r['end']['bank'], free=r['end']['free_transfers']))
    return annual, pd.DataFrame(ledger)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('sensitivity', 'guard', 'primary', 'output'):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    annual, ledger = compare(args.sensitivity, args.guard, args.primary)
    args.output.mkdir(parents=True, exist_ok=False)
    annual.to_csv(args.output / 'comparison.csv')
    ledger.to_csv(args.output / 'lineups.csv', index=False, encoding='utf-8-sig')
    print(annual)
