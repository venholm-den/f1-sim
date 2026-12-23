"""Matched rolling paths for pre-lock models and planning horizons."""
import argparse
import json
from pathlib import Path

import pandas as pd

from scripts.rolling_replay import (read_market, active, starting_team, forecast, score, plan_rolling,
                                    projected_prices, fantasy_scoring_for_season)
from scripts.expanded_history import digest

POLICIES = [(arm, width) for arm in ('control', 'combined') for width in (1, 3)]


def estimates(quote, history, calendar, evidence, *, arms=('control', 'combined')):
    """Future estimates use only scheduled events and information known at origin."""
    weeks = forecast(quote, history, calendar, momentum=False)
    for offset, week in enumerate(weeks[1:], 1):
        prices = projected_prices(quote, history, offset)
        for asset in week['drivers'] + week['constructors']:
            asset['price'] = prices[asset['code']]
    plans = {}
    for arm in arms:
        first = weeks[0].copy()
        if evidence and evidence['timing'] == 'timed':
            if (evidence['year'], evidence['round'], evidence['event']) != (
                    quote[0]['season'], first['round'], first['event']):
                raise ValueError('Wrong forecast origin')
            for kind in ('drivers', 'constructors'):
                pool = {row['code']: row for row in evidence[arm][kind]}
                if {a['code']:a['price'] for a in first[kind]} != {k:v['price'] for k,v in pool.items()}:
                    raise ValueError('Current market disagrees with simulation')
                first[kind] = [{**a, 'points': pool[a['code']]['points']} for a in first[kind]]
        plans[arm] = [first] + weeks[1:]
    return plans


def replay(year, evidence, *, direct=False):
    policies = POLICIES + ([('direct', 1), ('direct', 3)] if direct else [])
    arms = tuple(dict.fromkeys(arm for arm, _ in policies))
    data, market, source = read_market(Path.cwd(), year)
    _, prior, before = read_market(Path.cwd(), year-1)
    history = [a for n in sorted(prior) for a in active(prior[n])]
    rules = fantasy_scoring_for_season(year)['team']
    calendar = {int(e['roundNumber']): e for e in data['races']}
    states, used, rows = {}, set(), []
    for rnd in range(1, len(calendar)+1):
        quote = active(market[rnd])
        if rnd < 4:
            history.extend(quote)
            continue
        item = evidence.get((year, rnd))
        events = [calendar[n] for n in range(rnd, rnd+3) if n in calendar]
        models = estimates(quote, history, events, item, arms=arms)
        codes = {r['code'] for r in quote}
        reset = not states or any(not set(s['assets']) <= codes for s in states.values())
        if reset:
            recent = [a for a in history if a['season']==year and a['round']>=rnd-3]
            start = starting_team(quote, recent, rules)
            states = {k: dict(assets=start['current'], bank=start['bank'], next_free=rules['free_transfers'])
                      for k in policies}
        for arm, width in policies:
            key = arm, width
            prior_state = states[key]
            plan = plan_rolling(models[arm][:width], prior_state['assets'], prior_state['bank'],
                                prior_state['next_free'], rules=rules, triple_available=key not in used,
                                rounds_left=len(calendar)-rnd+1)
            step = states[key] = plan['steps'][0]
            if step['triple']:
                used.add(key)
            net = score(step, {a['code']:a['actual_points'] for a in quote})
            rows.append(dict(year=year, policy=f'{arm}_{width}', timing=item['timing'] if item else 'missing',
                             format='Sprint' if events[0]['sprint'] else 'Standard', reset=reset,
                             held=prior_state['assets'], bank_before=prior_state['bank'], net=net,
                             conditional=plan['steps'][1:], **step))
        history.extend(quote)
    return rows, [source, before]


def run(root, output, *, direct=False):
    path = root/'forecasts.json'
    if digest(path) != json.loads((root/'protocol.json').read_text())['forecasts']:
        raise ValueError('Unverified forecasts')
    data = json.loads(path.read_text())
    evidence = {(a['year'], a['round']): a for a in data}
    if len(evidence) != len(data):
        raise ValueError('Duplicate event')
    rows, sources = [], {}
    for year in (2024, 2025, 2026):
        results, sources[year] = replay(year, evidence, direct=direct)
        rows.extend(results)
    frame = pd.DataFrame(rows)
    scores = frame.pivot(index=['year','round','event','timing','format'], columns='policy', values='net')
    scores['model_only'] = scores.combined_1 - scores.control_1
    scores['plan_only'] = scores.control_3 - scores.control_1
    scores['joint_gain'] = scores.combined_3 - scores.control_1
    scores['interaction'] = scores.joint_gain - scores.model_only - scores.plan_only
    if direct:
        for width in (1, 3):
            scores[f'direct_gain_{width}'] = scores[f'direct_{width}'] - scores[f'combined_{width}']
    annual = scores.groupby(level='year').sum()
    paths = [Path(__file__), path, Path('scripts/rolling_replay.py'), Path('src/fantasy_rolling.py'),
             Path('src/fantasy_prices.py'), Path('scripts/fantasy_horizon_replay.py')]
    output.mkdir(parents=True, exist_ok=False)
    scores.to_csv(output/'events.csv')
    annual.to_csv(output/'annual.csv')
    (output/'replay.json').write_text(json.dumps(dict(activated=False, decisions=rows, sources=sources,
                                hashes={str(p):digest(p) for p in paths}), allow_nan=False, indent=2))
    print(annual.to_string())
    print(scores.groupby(level=['timing','format']).sum().to_string())
    print(scores.sum())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--direct', action='store_true', help='Include direct Fantasy projections from the input archive')
    args = parser.parse_args()
    run(args.root, args.output, direct=args.direct)
