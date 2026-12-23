"""Reconcile controls, check linked seasons and independently score 2026."""
import argparse
import json
from pathlib import Path

import pandas as pd

from scripts.audit_fantasy_2026 import audit
from scripts.claude_calendar import BASE, BASE_PIN, CONTROL
from scripts.unified_replay import digest


def read(path):
    return json.loads(path.read_bytes())['decisions']


def compare(paths, output):
    if digest(BASE) != BASE_PIN:
        raise ValueError('Benchmark changed')
    base = {(r['year'], r['round']): r for r in read(BASE) if r['policy'] == CONTROL}
    rows = list(base.values())
    for path in paths:
        control = []
        for row in read(path):
            if row['policy'] in (CONTROL, 'fix_control'):
                key = row['year'], row['round']
                expected = base[key]
                if any(row[k] != v for k, v in expected.items() if k != 'policy'):
                    raise ValueError(f'Control drift at {key}')
                control.append(key)
            elif row['policy'] != 'dynamic':
                rows.append(row)
        if sorted(control) != sorted(base):
            raise ValueError(f'Missing control in {path}')
    df = pd.DataFrame(rows)
    scores = df.pivot(index=['year', 'round', 'event', 'timing'], columns='policy', values='net')
    if scores.shape[0] != 71 or scores.isna().any().any():
        raise ValueError('Incomplete comparison')
    chips = df.dropna(subset=['chip']).pivot(index=['policy', 'year'], columns='chip', values='round')
    ledger = []
    for (name, year), group in df.groupby(['policy', 'year']):
        path = group.sort_values('round').to_dict('records')
        if any(a['end'] != b['start'] for a, b in zip(path, path[1:])):
            raise ValueError(f'Discontinuous holdings in {name} {year}')
        if year != 2026:
            continue
        # Keep the raw records so absent optional values never become NaN.
        raw = [r for r in rows if r['policy'] == name and r['year'] == year]
        for r, entry in zip(raw, audit(raw), strict=True):
            team = r['lineup']
            ledger.append(dict(policy=name, timing=r['timing'], **entry,
                               drivers=' '.join(team['drivers']), constructors=' '.join(team['constructors']),
                               boost=team['boost'], triple=team['triple'], bank=r['end']['bank'],
                               free=r['end']['free_transfers'], fix=json.dumps(r['fix']) if r['fix'] else ''))
    annual = scores.groupby(level='year').sum().T.astype(int)
    annual['minimum'] = annual.min(axis=1)
    annual['mean'] = annual[[2024, 2025, 2026]].mean(axis=1).round(1)
    annual['total'] = annual[[2024, 2025, 2026]].sum(axis=1)
    annual['margin'] = annual[2026] - annual.at[CONTROL, 2026]
    final = scores.loc[2026]
    timed = final[final.index.get_level_values('timing') == 'timed'].sum()
    annual['timed_margin'] = timed - timed[CONTROL]
    annual = annual.sort_values([2026, 'total'], ascending=False)
    output.mkdir(parents=True, exist_ok=False)
    annual.to_csv(output/'annual.csv')
    scores.to_csv(output/'events.csv')
    chips.to_csv(output/'chip_rounds.csv')
    pd.DataFrame(ledger).to_csv(output/'lineups.csv', index=False, encoding='utf-8-sig')
    (output/'inputs.json').write_text(json.dumps({str(p): digest(p) for p in [BASE, *paths]}, indent=2))
    print(annual.to_string())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('folders', nargs='+', type=Path)
    args = parser.parse_args()
    compare([folder/'replay.json' for folder in args.folders], args.output)
