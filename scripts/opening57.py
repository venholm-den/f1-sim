"""Opening squad exclusion placebo. This module does not select a strategy."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import json
from pathlib import Path

import pandas as pd

from scripts import eb55 as eb, weight55

BASE = Path('outputs/combined55/r1/replay.json')
PIN = '229e5606a55f428bf1d85640d46a4269b157c299cebb6dd758ce301fc279cd16'
CONTROL = 'combo_joint'
POLICIES = (CONTROL, *(f'exclude_{i}' for i in range(7)))


def exclusion(week, lineup, slot):
    assets = lineup['drivers'] + lineup['constructors']
    code = assets[slot]
    reduced = dict(week)
    for kind in ('drivers', 'constructors'):
        reduced[kind] = [a for a in week[kind] if a['code'] != code]
    if sum(len(week[k]) - len(reduced[k]) for k in ('drivers', 'constructors')) != 1:
        raise ValueError('Unmatched opening asset')
    return reduced, code


def replay(year):
    weights = weight55.train()
    cache = {}

    def choose(policy, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner):
        key = (rnd, json.dumps(state, sort_keys=True), boost)
        args = (state, boost, quote, prior, events, rnd, last, models, reference, rules)
        if key not in cache:
            if not state['played']:
                cache[key] = eb.choose('eb_plain', *args)
            elif models:
                cache[key] = weight55.choose(year, weights, 'weight_joint', *args)
            else:
                cache[key] = eb.engine.choose('opening_3', *args)
        report, row = deepcopy(cache[key])
        if state['played'] or policy == CONTROL:
            return report, row
        week, code = exclusion(row['projection'], row['lineup'], int(policy.split('_')[1]))
        ref = eb.engine.d.estimates(quote, prior, events[rnd])
        report = eb.engine.hybrid_report(week, state, prior, last, ref)
        chip = row['plan']['recommended']
        lineup = report['baseline'] if not chip else next(
            a['lineup'] for a in report['alternatives'] if a['chip']==chip)
        row.update(excluded=code, projection=week, lineup=lineup)
        return report, row

    return eb.engine.replay(year, archive=eb.ADAPTIVE, planners=dict.fromkeys(POLICIES), chooser=choose,
                            fix_threshold=lambda p,h,n: eb.threshold('fix_buffer',h,n))


def summarize(path, control):
    opening = path[0]
    a, b = opening['lineup'], control[0]['lineup']
    assets = a['drivers'] + a['constructors']
    if opening['chip'] != control[0]['chip'] or opening['excluded'] in assets:
        raise ValueError('Invalid exclusion')
    delta = sum(r['net'] for r in path) - sum(r['net'] for r in control)
    first = opening['net'] - control[0]['net']
    return dict(year=opening['year'], excluded=opening['excluded'], squad=' '.join(assets),
                boost=a['boost'], projected_delta=round(a['expected_net']-b['expected_net'], 3),
                opening_delta=first, later_delta=delta-first, delta=delta, net=sum(r['net'] for r in path))


def run(output):
    inputs = {**weight55.PINS, BASE: PIN}
    if any(eb.engine.u.digest(p) != pin for p, pin in inputs.items()):
        raise ValueError('Input drift')
    archived = json.loads(BASE.read_bytes())['decisions']
    entries, decisions = [], []
    with ProcessPoolExecutor(3) as pool:
        for year, rows in zip((2026, 2025, 2024), pool.map(replay, (2026, 2025, 2024)), strict=True):
            decisions.extend(rows)
            paths = {p:[r for r in rows if r['policy']==p] for p in POLICIES}
            control = paths[CONTROL]
            if control != [r for r in archived if r['policy']==CONTROL and r['year']==year]:
                raise ValueError('Unmatched control')
            for p,path in paths.items():
                if year == 2026:
                    eb.audit(path)
                if p != CONTROL:
                    entries.append(summarize(path, control))
            print(year, pd.DataFrame(entries[-7:]).to_string(index=False), flush=True)
    output.mkdir(parents=True,exist_ok=False)
    pd.DataFrame(entries).to_csv(output/'summary.csv',index=False)
    (output/'replay.json').write_text(json.dumps(dict(activated=False, decisions=decisions,
        hashes={str(p):v for p,v in inputs.items()}),allow_nan=False),encoding='utf8')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    run(parser.parse_args().output)
