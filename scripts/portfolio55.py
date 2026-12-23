"""Rolling price and transfer option value on ordinary weekends."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import json
from pathlib import Path

import pandas as pd

from scripts import hybrid_dynamic as engine
from scripts.audit_fantasy_2026 import audit
from scripts.dynamic_sensitivity import ADAPTIVE, PIN
from scripts.fix_challenge import threshold
from src.fantasy_prices import projected_prices
from src.fantasy_chip_strategy import State, _lineup, _market

BASE = Path('outputs/fix_challenge/r2/replay.json')
CHECK = '5bca8a168938b83ee011e279bd37c10825af59459f8e0f0aaa22f1a1fa355e2b'
CONTROL = 'portfolio_control'
# Points per million, points per carried transfer, and price forecast distance.
PARAMS = {CONTROL: None, 'portfolio_flex': (0, 3, 1), 'portfolio_value': (3, 0, 1),
          'portfolio_mix': (3, 3, 1), 'portfolio_long': (3, 3, 3)}


def objective(team, scores, gains, weight, carry):
    assets = team['drivers'] + team['constructors']
    net = sum(scores[c] for c in assets) + scores[team['boost']] + team['penalty']
    return round(net + weight * sum(gains[c] for c in assets) + carry * (team['next_free'] - 2), 6)


def choose_team(week, state, original, gains, weight, carry):
    ds, cs = _market(week['drivers'], week['constructors'])
    scores = {a['code']: a['points'] for a in ds + cs}
    current, free = state['current'], state['free_transfers']
    context = State(tuple(current), state['bank'], int(free == 3), frozenset(state['used']), state['played'])
    def tilt(group):
        return [dict(a, points=a['points'] + weight * gains[a['code']]) for a in group]

    # Price-tilted proposals include both spending and reserving the final free transfer.
    options = [original]
    for allowance in ([free, free-1] if carry else [free]):
        if not weight and allowance == free:
            continue
        team = _lineup(tilt(ds), tilt(cs), context, allowance, None, None, None)
        team.update(boost=max(team['drivers'], key=scores.get),
                    penalty=-10 * max(0, team['transfers'] - free),
                    next_free=2 + int(team['transfers'] < free))
        team['expected_net'] = objective(team, scores, gains, 0, 0)
        options.append(team)
    return max(options, key=lambda t: objective(t, scores, gains, weight, carry))


def season(year):
    cache = {}

    def choose(policy, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner):
        key = (rnd, json.dumps(state, sort_keys=True), boost)
        if key not in cache:
            cache[key] = engine.choose('opening_3', state, boost, quote, prior, events, rnd, last,
                                       models, reference, rules)
        report, row = deepcopy(cache[key])
        if (policy == CONTROL or row['plan']['recommended'] or state['rounds_left'] == 1
                or not state['current'] or set(state['current']) - {a['code'] for a in quote}):
            return report, row
        weight, carry, distance = PARAMS[policy]
        if row['plan']['chips'][1] in ('wildcard', 'limitless'):
            carry = 0
        if not weight and not carry:
            return report, row
        offset = min(state['rounds_left'] - 1, distance)
        history = [a for field in prior for a in field.values()]
        prices = projected_prices(quote, history, offset)
        gains = {a['code']: prices[a['code']] - a['price'] for a in quote}
        week = (models['equal'][0] if models else engine.d.estimates(
            quote, prior, {k: events[rnd][k] for k in ('name', 'sprint')})[0])
        team = choose_team(week, state, row['lineup'], gains, weight, carry)
        if team != row['lineup']:
            report['baseline'] = team
            row.update(source='portfolio', lineup=team, replaced_source=row['source'])
            if 'rolling_steps' in row:
                row['previous_steps'] = row.pop('rolling_steps')
        return report, row

    return engine.replay(year, archive=ADAPTIVE, planners=dict.fromkeys(PARAMS), chooser=choose,
                         fix_threshold=lambda p, h, n: threshold('fix_buffer', h, n))


def run(output):
    if engine.u.digest(BASE) != CHECK or engine.u.digest(ADAPTIVE / 'forecasts.json') != PIN:
        raise ValueError('Input drift')
    expected = {(r['year'], r['round']): r for r in json.loads(BASE.read_bytes())['decisions']
                if r['policy'] == 'fix_buffer'}
    rows = []
    with ProcessPoolExecutor(3) as pool:
        for path in pool.map(season, [2026, 2024, 2025]):
            for r in path:
                if r['policy'] == CONTROL and dict(r, policy='fix_buffer') != expected[r['year'], r['round']]:
                    raise ValueError('Control drift')
            for name in PARAMS:
                track = [r for r in path if r['policy'] == name]
                if track[0]['year'] == 2026:
                    audit(track)
                print(name, track[0]['year'], sum(r['net'] for r in track), flush=True)
            rows.extend(path)
    frame = pd.DataFrame(rows)
    scores = frame.pivot(index=['year','round','event','timing'], columns='policy', values='net')
    if (scores.shape != (71,len(PARAMS)) or scores.isna().any().any()
            or frame.dropna(subset=['chip']).duplicated(['policy','year','chip']).any()):
        raise ValueError('Incomplete or repeated')
    output.mkdir(exist_ok=False, parents=True)
    scores.to_csv(output/'events.csv')
    annual = scores.groupby(level='year').sum().T
    annual['total'] = annual.sum(axis=1)
    print(annual)
    annual.to_csv(output/'annual.csv')
    hashes = {str(p):engine.u.digest(p) for p in [BASE, ADAPTIVE/'forecasts.json', Path(__file__),
                                                Path(engine.__file__)]}
    (output/'replay.json').write_text(json.dumps(dict(activated=False, hashes=hashes, decisions=rows),
                                                 indent=2, allow_nan=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    run(parser.parse_args().output)
