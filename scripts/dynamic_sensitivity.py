"""Repeat full season paths with a shorter horizon or prior-trained adaptive blend."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

import pandas as pd

from scripts import hybrid_dynamic as original

ADAPTIVE = Path('outputs/hybrid_fantasy/r1/replay_input')
PIN = 'ad43343cc2066efa4a7409a70dba99f65e48aa6e97f3c282a66daeb615c33d95'
SETTINGS = (('fixed', 3), ('fixed', 2), ('adaptive', 3))


def label(policy, blend, width):
    if policy == 'dynamic':
        return policy
    family, horizon = policy.split('_')
    return f"{blend}_{family}_{width if horizon == '3' else 1}"


def simulate(task):
    year, blend, width = task
    folder = ADAPTIVE if blend == 'adaptive' else original.h.ROOT
    rows = original.replay(year, horizon=width, archive=folder)
    # The one-week fixed control is independent of proposal horizon.
    return [dict(r, policy=label(r['policy'],blend,width)) for r in rows
            if not (width == 2 and r['policy']=='equal_1')]


def run(output):
    inputs = {**original.PINS, ADAPTIVE/'forecasts.json':PIN}
    for path, expected in inputs.items():
        if original.u.digest(path) != expected:
            raise ValueError(f'Input changed: {path}')
    tasks = [(year,blend,width) for blend,width in SETTINGS for year in (2026,2025,2024)]
    base = { (r['year'],r['round']):r for r in json.loads(original.BASE.read_text())['decisions']
             if r['policy']=='dynamic'}
    rows = []
    with ProcessPoolExecutor(6) as pool:
        for task, season in zip(tasks, pool.map(simulate,tasks), strict=True):
            for r in season:
                if r['policy']=='dynamic':
                    expected = base[r['year'],r['round']]
                    if any(r[k] != v for k,v in expected.items()):
                        raise ValueError('Unmatched dynamic control')
                    if task[1:] != SETTINGS[0]:
                        continue
                rows.append(r)
    frame = pd.DataFrame(rows)
    scores = frame.pivot(index=['year','round','event','timing'], columns='policy', values='net')
    if (scores.shape != (71,12) or scores.isna().any().any()
            or frame.dropna(subset=['chip']).duplicated(['policy','year','chip']).any()):
        raise ValueError('Incomplete season or reused chip')
    annual = scores.groupby(level='year').sum().T
    annual['total'] = annual.sum(axis=1)
    annual['vs_2026'] = annual[2026] - annual.loc['dynamic',2026]
    output.mkdir(parents=True,exist_ok=False)
    annual.to_csv(output/'annual.csv')
    scores.to_csv(output/'events.csv')
    files = [*inputs,Path(__file__),Path(original.__file__),Path(original.d.__file__),
             Path(original.h.__file__),Path(original.u.__file__),ADAPTIVE/'protocol.json',
             original.h.ROOT/'protocol.json']
    hashes = {str(p):original.u.digest(p) for p in files}
    (output/'replay.json').write_text(json.dumps(dict(activated=False, hashes=hashes,
        decisions=rows),allow_nan=False,indent=2))
    print(annual.sort_values(2026,ascending=False).to_string())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    run(parser.parse_args().output)
