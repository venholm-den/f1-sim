"""Continuous season replay of equal-mix chip planning with consensus transfers."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

import pandas as pd

from scripts import unified_replay as u

ROOT = Path('outputs/hybrid_fantasy/equal-r1')
HISTORY = Path('outputs/unified_replay/r2/events.csv')
PINS = {
    ROOT/'forecasts.json': '51a9c8eeaad6e31c1d43c28d4c5134b8d3a39dd113cd68058e3130005b27b029',
    ROOT/'events.csv': 'cf668da9cf8617572a87bfc2c42db6e49612383d55ead1d3ca5330e9c773cd16',
    HISTORY: '0717f2d1f8ff104d7c924f2d51b3ebdafb72555862271ffc01ffe2af3aa2fb5e',
}
POLICIES = ('equal_3', 'consensus_3', 'opening_3')


def rolling(weeks, state, rules):
    return u.plan_rolling(weeks, state['current'], state['bank'], state['free_transfers'],
                          rules=rules, triple_available=False, rounds_left=state['rounds_left'])['steps']


def hold(weeks, state, boost, rules):
    current = state['current']
    week = weeks[0]
    values = {a['code']: a['points'] for a in week['drivers'] + week['constructors']}
    if boost not in current or boost not in {a['code'] for a in week['drivers']}:
        raise ValueError('Invalid held boost')
    carry = rules['free_transfers'] + int(state['free_transfers'] > 0)
    step = dict(event=week['event'], round=week['round'], assets=current, bank=state['bank'],
                free_transfers=state['free_transfers'], next_free=carry, transfers_in=[], transfers_out=[],
                boost=boost, triple=None, transfer_penalty=0,
                expected_points=round(sum(values[c] for c in current + [boost]), 2))
    following = dict(state, free_transfers=carry, rounds_left=state['rounds_left']-1)
    return [step] + (rolling(weeks[1:], following, rules) if len(weeks)>1 else [])


def select(paths, models, opening=False):
    """Compare each fixed path against Keep under each opening projection."""
    gains = {}
    for name, path in paths.items():
        if len(path) != len(models['equal']):
            raise ValueError('Mismatched path length')
        step = path[0]
        keep = paths['keep'][0]
        future = 0 if opening else sum(a['expected_points'] - b['expected_points']
                                      for a, b in zip(path[1:], paths['keep'][1:], strict=True))
        gains[name] = {}
        for arm in ('direct', 'form'):
            week = models[arm][0]
            points = {a['code']: a['points'] for a in week['drivers'] + week['constructors']}
            def score(s):
                return sum(points[c] for c in sorted(s['assets'])) + points[s['boost']] + s['transfer_penalty']
            gains[name][arm] = round(score(step) - score(keep) + future, 6)
    winner = max(('keep', 'equal', 'direct', 'form'), key=lambda k: min(gains[k].values()))
    return winner, gains


def decide(policy, models, state, boost, prior, last, reference, future, rules, timed):
    report, row = u.choose(models['equal'], state, prior, last, reference, future, rules)
    row['source'] = 'equal' if timed else 'fallback'
    if policy == 'equal_3' or not timed or not row['rolling_steps']:
        return report, row
    paths = dict(keep=hold(models['equal'], state, boost, rules), equal=row['rolling_steps'],
                 direct=rolling(models['direct'], state, rules), form=rolling(models['form'], state, rules))
    winner, gains = select(paths, models, policy == 'opening_3')
    step = paths[winner][0]
    first = models['equal'][0]
    team = set(step['assets'])
    baseline = report['baseline']
    lineup = dict(baseline, boost=step['boost'], transfers_in=step['transfers_in'],
                  transfers_out=step['transfers_out'], transfers=len(step['transfers_in']),
                  penalty=step['transfer_penalty'], next_bank=step['bank'], next_free=step['next_free'],
                  cost=round(baseline['budget']-step['bank'], 6), expected_net=step['expected_points'])
    for kind in ('drivers','constructors'):
        lineup[kind] = [a['code'] for a in first[kind] if a['code'] in team]
    report['baseline'] = lineup
    row.update(source=winner, gains=gains, rolling_steps=paths[winner], lineup=lineup)
    return report, row


def replay(year):
    evidence, sources = u.archive(ROOT)
    data, market, source = u.read_market(Path.cwd(), year)
    previous, old, before = u.read_market(Path.cwd(), year-1)
    if source != sources[str(year)] or before != sources[str(year-1)]:
        raise ValueError('Market source mismatch')
    rules = u.fantasy_scoring_for_season(year)['team']
    prior = [u.outcomes(previous, n, u.active(old[n])) for n in sorted(old)]
    events = {int(e['roundNumber']): e for e in data['races']}
    states = {p:dict(current=[], bank=0., free_transfers=2, played=0, rounds_left=len(events), used=[])
              for p in POLICIES}
    boosts = dict.fromkeys(POLICIES)
    rows, last = [], {}
    for rnd, event in sorted(events.items()):
        field = u.active(market[rnd])
        quote = [{k:a[k] for k in ('season','round','asset_id','asset_type','code','price')} for a in field]
        calendar = [{k:events[n][k] for k in ('name','sprint')} for n in range(rnd,min(rnd+3,len(events)+1))]
        item = evidence.get((year,rnd))
        timing = item['timing'] if item else 'missing'
        plans = u.estimates(quote, [a for r in prior for a in r.values()], calendar, item, arms=u.ARMS)
        reference = u.form(quote, prior, calendar[0])
        models = dict(equal=plans['direct'], direct=plans['control'], form=[reference[0], *plans['direct'][1:]])
        future = u.future_gains(quote, prior, events, rnd, reference[0])
        choices = {p:decide(p, models, states[p], boosts[p], prior, last, reference, future, rules,
                            timing == 'timed') for p in POLICIES}
        last.update({a['code']:a['price'] for a in quote})
        for report, row in choices.values():
            row['fix'] = None
            hurdle = row['plan']['post_q_hurdle']
            if hurdle is not None:
                fix = u.after_qualifying(dict(report, rounds_left=1), event, field, prior, last)
                if fix and fix['expected_gain_remaining'] > hurdle:
                    row['fix'] = dict(fix, reserve=hurdle)
        result = u.outcomes(data, rnd, field)
        actual = {c:a['actual_points'] for c,a in result.items()}
        protected = {c:actual[c]+a['protection'] for c,a in result.items()}
        race = {c:a['race_points'] for c,a in result.items()}
        for p, (report,row) in choices.items():
            score = u.settle(report, row['plan']['recommended'], actual, no_negative=protected,
                             fix=row['fix'], remaining_actual=race)
            rows.append(dict(year=year, round=rnd, event=event['name'], policy=p, timing=timing,
                             start=states[p], held_boost=boosts[p], chip=score['chip'],
                             end=score['next_week'], net=score['net'], **row))
            states[p] = score['next_week']
            if score['chip'] != 'limitless':
                boosts[p] = row['lineup']['boost']
            if boosts[p] not in states[p]['current'] or states[p]['bank'] < 0 or len(set(states[p]['current'])) != 7:
                raise ValueError('Invalid team after settlement')
        prior.append(result)
    return rows


def run(output):
    for path, pin in PINS.items():
        if u.digest(path) != pin:
            raise ValueError(f'Changed evidence {path}')
    with ProcessPoolExecutor(3) as pool:
        rows = [row for season in pool.map(replay, (2024,2025,2026)) for row in season]
    df = pd.DataFrame(rows)
    keys = ['year','round','event','timing']
    scores = df.pivot(index=keys, columns='policy', values='net')
    equal = pd.read_csv(ROOT/'events.csv').set_index(keys)
    history = pd.read_csv(HISTORY).set_index(keys)
    pd.testing.assert_series_equal(scores.equal_3, equal.equal_3)
    for col in ('direct_3','form_3'):
        pd.testing.assert_series_equal(equal[col], history[col])
    scores = scores.join(history[['control_3','direct_3','form_3']])
    if scores.isna().any().any() or df.dropna(subset=['chip']).duplicated(['year','policy','chip']).any():
        raise ValueError('Unmatched race or reused chip')
    scores['vs_equal'] = scores.consensus_3 - scores.equal_3
    annual = scores.groupby(level='year').sum()
    output.mkdir(parents=True, exist_ok=False)
    scores.to_csv(output/'events.csv')
    annual.to_csv(output/'annual.csv')
    files = [*PINS, Path(__file__), Path(u.__file__), ROOT/'protocol.json']
    protocol = dict(activated=False, hashes={str(f):u.digest(f) for f in files}, decisions=rows)
    (output/'replay.json').write_text(json.dumps(protocol, allow_nan=False, indent=2))
    print(annual.to_string(), scores.sum(), sep='\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    run(parser.parse_args().output)
