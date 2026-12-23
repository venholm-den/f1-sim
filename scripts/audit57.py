"""Compare complete season trajectories and independently rescore the 2026 ledger."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path

import pandas as pd

from scripts.audit_fantasy_2026 import CHIPS, audit

BASE = Path('outputs/combined55/r1/replay.json')
PIN = '229e5606a55f428bf1d85640d46a4269b157c299cebb6dd758ce301fc279cd16'
CONTROL = 'combo_joint'


def key(row):
    return row['year'], row['round']


def validate(rows, control):
    if [key(r) for r in rows] != [key(r) for r in control]:
        raise ValueError('Incomplete or repeated weekend')
    for row, ref in zip(rows, control, strict=True):
        if (row['event'], row['timing']) != (ref['event'], ref['timing']):
            raise ValueError('Event or timing drift')
        if row['round'] == 1:
            expected, boost = ref['start'], None
        if row['start'] != expected or row['held_boost'] != boost:
            raise ValueError(f'Broken continuity at {key(row)}')
        chip = row['chip']
        used = set(expected['used'])
        if chip is not None:
            if chip not in CHIPS - used:
                raise ValueError('Invalid chip inventory')
            used.add(chip)
        expected = row['end']
        if (expected['used'] != sorted(used) or expected['played'] != row['round']
                or expected['rounds_left'] != ref['end']['rounds_left']
                or len(set(expected['current'])) != 7 or expected['bank'] < 0
                or not isfinite(row['net'])):
            raise ValueError(f'Invalid closing state at {key(row)}')
        if chip != 'limitless':
            boost = row['lineup']['boost']


def collect(paths):
    data = BASE.read_bytes()
    if sha256(data).hexdigest() != PIN:
        raise ValueError('Changed reference archive')
    control = sorted((r for r in json.loads(data)['decisions'] if r['policy'] == CONTROL), key=key)
    results = {CONTROL: control}
    hashes = {str(BASE): PIN}
    for path in paths:
        data = path.read_bytes()
        hashes[str(path)] = sha256(data).hexdigest()
        groups = defaultdict(list)
        for r in json.loads(data)['decisions']:
            groups[r['policy']].append(r)
        if sorted(groups.pop(CONTROL, []), key=key) != control:
            raise ValueError(f'Control drift in {path}')
        for name, rows in groups.items():
            if name in results:
                raise ValueError(f'Duplicate policy {name}')
            results[name] = sorted(rows, key=key)
    return results, hashes


def compare(output, folders):
    paths, hashes = collect([folder/'replay.json' for folder in folders])
    ledger = []
    for name, path in paths.items():
        validate(path, paths[CONTROL])
        season = [r for r in path if r['year'] == 2026]
        for r, score in zip(season, audit(season), strict=True):
            t = r['lineup']
            ledger.append(dict(policy=name, **score, timing=r['timing'], source=r['source'],
                               drivers=' '.join(t['drivers']), constructors=' '.join(t['constructors']),
                               boost=t['boost'], triple=t['triple'], cost=t['cost'], budget=t['budget'],
                               transfers_in=' '.join(t['transfers_in']), transfers_out=' '.join(t['transfers_out']),
                               bank=r['end']['bank'], free=r['end']['free_transfers'],
                               fix=json.dumps(r['fix']) if r['fix'] else ''))
    frame = pd.DataFrame([r for path in paths.values() for r in path])
    events = frame.pivot(index=['year','round','event','timing'], columns='policy', values='net')
    annual = events.groupby(level='year').sum().T
    annual['total'] = annual.sum(axis=1)
    annual['delta'] = annual[2026] - annual.at[CONTROL, 2026]
    annual['vs_target'] = annual[2026] - 5700
    annual['total_delta'] = annual['total'] - annual.at[CONTROL, 'total']
    annual = annual.sort_values([2026, 'total'], ascending=False)
    output.mkdir(parents=True, exist_ok=False)
    annual.to_csv(output/'annual.csv')
    events.to_csv(output/'events.csv')
    pd.DataFrame(ledger).to_csv(output/'lineups.csv', index=False, encoding='utf-8-sig')
    (output/'inputs.json').write_text(json.dumps(hashes, indent=2), encoding='utf-8')
    return annual


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('folders', nargs='+', type=Path)
    args = parser.parse_args()
    print(compare(args.output, args.folders).to_string())
