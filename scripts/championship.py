"""Rolling championship replay with forecast wealth and transfer opportunity cost."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

import pandas as pd

from scripts import unified_hybrid as h
from scripts import unified_replay as u

POLICIES = ('opening_3', 'resources', 'championship')
CONTROL = Path('outputs/unified_hybrid/r1/events.csv')
PINS = {**h.PINS, CONTROL:'f6ee00cacea7fcde88ac71504c1c6b7f8b81b991059e69334bc3dd5c003c11c0'}


def prices(week):
    return {a['code']:a['price'] for a in week['drivers'] + week['constructors']}


def option(assets, bank, free, weeks):
    """Points-equivalent utility above the fixed 100m, two-transfer reference."""
    if len(weeks) < 2:
        return 0.
    next_prices = prices(weeks[1])
    wealth = bank + sum(next_prices[c] for c in assets)
    return round(2*(wealth-100) + 3*(free-2), 6)


def chip_calendar(report, weeks, future):
    def value(lineup):
        owned = report['current'] if lineup['restores'] else lineup['drivers'] + lineup['constructors']
        return option(owned, lineup['next_bank'], lineup['next_free'], weeks)
    base = value(report['baseline'])
    adjusted = [dict(a, gain=round(a['gain'] + value(a['lineup']) - base, 6))
                if a['available'] else a for a in report['alternatives']]
    return u.plan_calendar(dict(report, alternatives=adjusted), future)


def decide(policy, models, state, boost, prior, last, reference, future, rules, timed):
    if policy == 'opening_3' or not timed:
        return h.decide(policy, models, state, boost, prior, last, reference, future, rules, timed)
    weeks = models['equal']
    report, row = u.choose(weeks, state, prior, last, reference, future, rules)
    row['source'] = 'equal'
    if row['missing'] or len(weeks) == 1:
        return h.decide('opening_3', models, state, boost, prior, last, reference, future, rules, timed)
    if policy == 'championship':
        # u.choose substitutes the rolling move into baseline on ordinary rounds.
        # Recover the one-week anchor against which every chip gain was measured.
        anchor = report
        if row['rolling_steps']:
            one_week = u.chip_strategy(weeks[0], **state)['baseline']
            anchor = dict(report, baseline=one_week)
        plan = chip_calendar(anchor, weeks, future)
        chip = plan['recommended']
        row['original_chip'] = row['plan']['recommended']
        row['plan'] = plan
        if chip:
            row['lineup'] = next(a['lineup'] for a in report['alternatives'] if a['chip'] == chip)
            row['rolling_steps'] = []
        elif not row['rolling_steps'] and state['current']:
            row['rolling_steps'] = h.rolling(weeks, state, rules)
            row['lineup'] = report['baseline']
        elif not state['current']:
            row['lineup'] = report['baseline']
    if not row['rolling_steps']:
        return report, row
    paths = dict(keep=h.hold(weeks, state, boost, rules), equal=row['rolling_steps'])
    for name in ('direct', 'form'):
        paths[name] = h.rolling(models[name], state, rules)
    _, gains = h.select(paths, models, opening=True)
    options = {k:option(v[0]['assets'], v[0]['bank'], v[0]['next_free'], weeks) for k,v in paths.items()}
    winner = max(paths, key=lambda k:round(min(gains[k].values()) + options[k], 6))
    step = paths[winner][0]
    baseline = report['baseline']
    lineup = dict(baseline, boost=step['boost'], transfers_in=step['transfers_in'],
                  transfers_out=step['transfers_out'], transfers=len(step['transfers_in']),
                  penalty=step['transfer_penalty'], next_bank=step['bank'], next_free=step['next_free'],
                  cost=round(baseline['budget']-step['bank'], 6), expected_net=step['expected_points'])
    for kind in ('drivers','constructors'):
        lineup[kind] = [a['code'] for a in weeks[0][kind] if a['code'] in step['assets']]
    report['baseline'] = lineup
    row.update(source=winner, gains=gains, options=options,
               rolling_steps=paths[winner], lineup=lineup)
    return report, row


def replay(year):
    evidence, sources = u.archive(h.ROOT)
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
                             wealth=round(score['next_week']['bank'] + sum(last[c] for c in score['next_week']['current']), 6),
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
    pd.testing.assert_series_equal(scores.opening_3, pd.read_csv(CONTROL).set_index(keys).opening_3)
    if scores.isna().any().any() or df.dropna(subset=['chip']).duplicated(['year','policy','chip']).any():
        raise ValueError('Unmatched race or reused chip')
    scores['vs_opening'] = scores.championship - scores.opening_3
    annual = scores.groupby(level='year').sum()
    df['fees'] = df.lineup.map(lambda a:a['penalty'])
    df['carry'] = df.end.map(lambda s:int(s['free_transfers'] == 3))
    detail = df.groupby(['year','policy']).agg(average=('wealth','mean'), closing=('wealth','last'),
                                                fees=('fees','sum'), carry=('carry','sum'), chips=('chip','count'))
    output.mkdir(parents=True, exist_ok=False)
    scores.to_csv(output/'events.csv')
    annual.to_csv(output/'annual.csv')
    detail.to_csv(output/'value.csv')
    files = [*PINS, Path(__file__), Path(h.__file__), Path(u.__file__), h.ROOT/'protocol.json']
    protocol = dict(activated=False, hashes={str(f):u.digest(f) for f in files}, decisions=rows)
    (output/'replay.json').write_text(json.dumps(protocol, allow_nan=False, indent=2))
    print(annual.to_string(), scores.sum(), detail.to_string(), sep='\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    run(parser.parse_args().output)
