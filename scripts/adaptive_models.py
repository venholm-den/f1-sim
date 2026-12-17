"""Offline walk-forward comparison, updated once after each reconstructed weekend."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from statistics import mean

import numpy as np
import pandas as pd

from src.venues import resolve_venue

KEYS = ['timing', 'objective', 'format', 'selector']
ARMS = ('control', 'combined')
POLICIES = ('Best draft', 'Free transfers', 'Paid transfers allowed')


def choose(history, kind, circuit):
    """Shrink earlier visits to this circuit toward three same-format observations."""
    form = [gain for f, _, gain in history if f == kind]
    venue = [gain for _, c, gain in history if c == circuit]
    prior = mean(form) if form else 0.
    blended = (sum(venue) + 3 * prior) / (3 + len(venue))
    def pick(value):
        return 'combined' if len(form) >= 3 and value > 0 else 'control'
    return dict(format_only=pick(prior), adaptive=pick(blended)), dict(
        prior_format=len(form), prior_venue=len(venue), format_gain=prior, blended_gain=blended)


def replay(frame, objective):
    value = 'loss' if objective == 'race' else 'net'
    sign = -1 if objective == 'race' else 1
    history = defaultdict(list)
    rows = []
    for (year, rnd), group in frame.groupby(['year', 'round'], sort=True):
        pair = group[group.arm.isin(ARMS)].set_index('arm')
        if (len(pair) != 2 or set(pair.index) != set(ARMS) or not np.isfinite(pair[value]).all()
                or any(pair[k].nunique() != 1 for k in ('format', 'event', 'timing', 'stage'))):
            raise ValueError('Expected a unique matched weekend')
        event, kind, timing, stage = pair.loc['control', ['event', 'format', 'timing', 'stage']]
        circuit = resolve_venue(year, event)['circuit_id']
        if not circuit or timing not in ('timed', 'stage_only'):
            raise ValueError('Unknown circuit or timing')
        picks, evidence = choose(history[timing], kind, circuit)
        for selector, arm in {**{a:a for a in ARMS}, **picks}.items():
            score = pair.at[arm, value]
            fields = (pair.loc[arm, ['q_mae', 'finish_mae', 'win_brier', 'podium_brier', 'dnf_brier']].to_dict()
                      if objective == 'race' else {'vs_keep': pair.at[arm, 'vs_keep']})
            rows.append(dict(year=year, round=rnd, event=event, circuit=circuit, format=kind,
                             stage=stage, timing=timing, objective=objective, selector=selector,
                             arm=arm, score=score, **evidence, **fields,
                             vs_control=sign*(score - pair.at['control', value]),
                             vs_combined=sign*(score - pair.at['combined', value])))
        gain = sign * (pair.at['combined', value] - pair.at['control', value])
        history[timing].append((kind, circuit, gain))
    return rows


def summarize(frame):
    rng = np.random.default_rng(20261217)
    result = []
    for key, rows in frame.groupby(KEYS):
        item = dict(zip(KEYS, key))
        item.update(n=len(rows), combined=int(rows.arm.eq('combined').sum()), score=rows.score.mean())
        for col in ('vs_control', 'vs_combined', 'vs_keep'):
            sample = rows[col].dropna()
            if len(sample):
                item[col] = sample.mean()
                bootstrap = rng.choice(sample, size=(10000, len(sample))).mean(axis=1)
                item[col+'_low'], item[col+'_high'] = np.quantile(bootstrap, [.025, .975])
        result.append(item)
    return pd.DataFrame(result)


def run(output):
    files = [Path('outputs') / name / 'r1/events.csv' for name in ('combined_prelock', 'combined_fantasy')]
    race, fantasy = [pd.read_csv(p) for p in files]
    results = replay(race, 'race')
    for policy in POLICIES:
        results.extend(replay(fantasy[fantasy.policy == policy], policy))
    choices = pd.DataFrame(results)
    later = summarize(choices[choices.year > 2024])
    annual = choices.groupby(['year']+KEYS).agg(
        weekends=('score','size'), score=('score','mean'), vs_control=('vs_control','mean'),
        vs_combined=('vs_combined','mean'), vs_keep=('vs_keep','mean'))
    output.mkdir(parents=True, exist_ok=False)
    choices.to_csv(output/'choices.csv', index=False)
    later.to_csv(output/'evaluation.csv', index=False)
    annual.to_csv(output/'annual.csv')
    sources = {str(p):hashlib.sha256(p.read_bytes()).hexdigest()
               for p in [*files, Path(__file__), Path('src/venues.py')]}
    (output/'protocol.json').write_text(json.dumps(dict(activated=False, sources=sources,
        evaluation=[2025, 2026], updating='after each earlier weekend', seed=20261217), indent=2))
    print(later.query("timing == 'timed' and selector == 'adaptive'").round(4).to_string(index=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    run(parser.parse_args().output)
