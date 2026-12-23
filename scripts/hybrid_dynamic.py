"""Compare equal-mix proposals while retaining the original dynamic calendar."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
from statistics import mean

import pandas as pd

from scripts import dynamic_chips as d
from scripts import unified_hybrid as h
from scripts import unified_replay as u

BASE = Path('outputs/dynamic_chips/r1/replay.json')
PINS = {BASE:'fe55e932036c92b8eaac9219de2c0d91449577d3575c3cfb18b54d6f0daf3c12',
        h.ROOT/'forecasts.json':h.PINS[h.ROOT/'forecasts.json']}
POLICIES = ('dynamic', 'equal_1', 'equal_3', 'opening_3', 'consensus_3')


def hybrid_report(week, state, prior, last, reference):
    # The historical deviations stay fixed; recenter on each hybrid opening mean.
    base, residuals, _ = reference
    centers = {a['code']:a['points'] for a in base['drivers']}
    draws, clipped = {}, {}
    for a in week['drivers'] + week['constructors']:
        code = a['code']
        if code in centers and code in residuals:
            draws[code] = [a['points'] + x - centers[code] for x in residuals[code]]
        protection = mean([0.] + [r[code]['protection'] for r in prior[-12:] if code in r])
        clipped[code] = max(0., a['points'] + protection)
    missing = sorted(set(state['current']) - clipped.keys())
    inactive = [dict(code=c, price=last[c], points=-10000.) for c in missing]
    pool = dict(week, drivers=week['drivers'] + inactive)
    draws.update({c: [-10000.] * 12 for c in missing})
    return u.chip_strategy(pool, **state, draws=draws, clipped=None if missing else clipped)


def choose(policy, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner=None):
    hybrid = policy != 'dynamic' and models is not None
    anchor = (hybrid_report(models['equal'][0], state, prior, last, reference) if hybrid else
              d.view(quote, prior, events[rnd], state, last))
    plan = (planner or d.calendar)(anchor, quote, prior, events, rnd, state, last)
    chip = plan['recommended']
    if hybrid and policy != 'equal_1':
        report, row = h.decide(policy, models, state, boost, prior, last, reference,
                               plan['gains'][1:], rules, True)
        if row['plan'] != {k:v for k,v in plan.items() if k != 'gains'}:
            raise ValueError('Calendar drift')
        row['plan'] = plan
        return report, row
    lineup = anchor['baseline'] if not chip else next(
        a['lineup'] for a in anchor['alternatives'] if a['chip']==chip)
    return anchor, dict(plan=plan, lineup=lineup, source='equal' if hybrid else 'form')


def replay(year, *, horizon=3, archive=h.ROOT, planners=None, chooser=None, fix_threshold=None):
    if horizon not in (2, 3):
        raise ValueError('Expected a two or three round horizon')
    evidence, sources = u.archive(archive)
    data, market, source = d.read_market(Path.cwd(), year)
    earlier, previous, before = d.read_market(Path.cwd(), year-1)
    if sources[str(year)] != source or sources[str(year-1)] != before:
        raise ValueError('Market drift')
    prior = [d.outcomes(earlier, n, d.active(previous[n])) for n in sorted(previous)]
    rules = u.fantasy_scoring_for_season(year)['team']
    events = {int(e['roundNumber']):e for e in data['races']}
    states = {k:dict(current=[],bank=0.,free_transfers=2,played=0,rounds_left=len(events),used=[])
              for k in (POLICIES if planners is None else planners)}
    boosts, rows, last = dict.fromkeys(states), [], {}
    for rnd, event in sorted(events.items()):
        field = d.active(market[rnd])
        quote = [{k:a[k] for k in ('season','round','asset_id','asset_type','code','price')} for a in field]
        item = evidence.get((year,rnd))
        timing = item['timing'] if item else 'missing'
        reference = models = None
        if timing == 'timed':
            calendar = [{k:events[n][k] for k in ('name','sprint')}
                        for n in range(rnd, min(rnd+horizon,len(events)+1))]
            plans = u.estimates(quote, [a for r in prior for a in r.values()], calendar, item, arms=u.ARMS)
            reference = u.form(quote, prior, calendar[0])
            models = dict(equal=plans['direct'], direct=plans['control'], form=[reference[0], *plans['direct'][1:]])
        decisions = {}
        for p,state in states.items():
            if planners is None and p != 'dynamic' and models is None and state == states['dynamic']:
                decisions[p] = deepcopy(decisions['dynamic'])
            else:
                mode = p if planners is None or chooser is not None else 'opening_3'
                decisions[p] = (chooser or choose)(mode, state, boosts[p], quote, prior, events, rnd, last,
                                      models, reference, rules, planner=planners[p] if planners else None)
        last.update({a['code']:a['price'] for a in quote})
        for p, (report, row) in decisions.items():
            row['fix'] = None
            hurdle = row['plan']['post_q_hurdle']
            if fix_threshold is not None:
                hurdle = fix_threshold(p, hurdle, states[p]['rounds_left'])
                row['exercise_threshold'] = hurdle
            if hurdle is not None:
                fix = d.after_qualifying(dict(report,rounds_left=1), event, field, prior, last)
                if fix and fix['expected_gain_remaining'] > hurdle:
                    row['fix'] = dict(fix,reserve=hurdle)
        result = d.outcomes(data,rnd,field)
        actual = {c:a['actual_points'] for c,a in result.items()}
        protected = {c:actual[c]+a['protection'] for c,a in result.items()}
        race = {c:a['race_points'] for c,a in result.items()}
        for p,(report,row) in decisions.items():
            score = d.settle(report,row['plan']['recommended'],actual,no_negative=protected,
                             fix=row['fix'],remaining_actual=race)
            rows.append(dict(year=year,round=rnd,event=event['name'],policy=p,timing=timing,
                             start=states[p],held_boost=boosts[p],chip=score['chip'],end=score['next_week'],
                             net=score['net'],**row))
            states[p] = score['next_week']
            if score['chip'] != 'limitless':
                boosts[p] = row['lineup']['boost']
            if boosts[p] not in states[p]['current'] or len(set(states[p]['current'])) != 7 or states[p]['bank'] < 0:
                raise ValueError('Invalid carried state')
        prior.append(result)
        print(year,rnd,flush=True)
    return rows


def validate(rows, expected):
    current = [r for r in rows if r['policy']=='dynamic']
    for row, old in zip(current,expected,strict=True):
        if any(row[k]!=old[k] for k in old):
            raise ValueError(f"Control drift at {row['year']} R{row['round']}")
    frame = pd.DataFrame(rows)
    scores = frame.pivot(index=['year','round','event','timing'],columns='policy',values='net')
    if (scores.isna().any().any() or set(scores.columns)!=set(POLICIES)
            or frame.dropna(subset=['chip']).duplicated(['year','policy','chip']).any()):
        raise ValueError('Unmatched scores or repeated chip')
    return scores


def run(output, years):
    for path,pin in PINS.items():
        if u.digest(path)!=pin:
            raise ValueError('Benchmark checksum mismatch')
    with ProcessPoolExecutor(len(years)) as pool:
        rows = [r for season in pool.map(replay,years) for r in season]
    expected = [r for r in json.loads(BASE.read_text())['decisions']
                if r['policy']=='dynamic' and r['year'] in years]
    scores = validate(rows,expected)
    annual = scores.groupby(level='year').sum()
    files = [*PINS,Path(__file__),Path(d.__file__),Path(h.__file__),Path(u.__file__),h.ROOT/'protocol.json']
    output.mkdir(parents=True,exist_ok=False)
    scores.to_csv(output/'events.csv')
    annual.to_csv(output/'annual.csv')
    protocol = dict(activated=False,hashes={str(p):u.digest(p) for p in files},decisions=rows)
    (output/'replay.json').write_text(json.dumps(protocol,allow_nan=False,indent=2))
    print(annual.to_string())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--all-years',action='store_true')
    args = parser.parse_args()
    run(args.output, (2024,2025,2026) if args.all_years else (2026,))
