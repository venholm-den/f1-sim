"""Offline full-season comparison of projection and transfer policies with six chips."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
from statistics import mean

import pandas as pd

from scripts.dynamic_chips import view
from scripts.expanded_history import digest
from scripts.joint_replay import estimates, plan_rolling, fantasy_scoring_for_season
from scripts.six_chip_replay import (
    active, after_qualifying, chip_strategy, estimates as form, outcomes, read_market, settle,
)
from src.fantasy_chip_calendar import opportunities, plan_calendar

ARMS = ('control', 'direct')
POLICIES = {f'{arm}_{width}': (arm, width) for arm in (*ARMS, 'form') for width in (1, 3)}


def archive(root):
    path = root / 'forecasts.json'
    protocol = json.loads((root / 'protocol.json').read_text())
    if digest(path) != protocol['forecasts']:
        raise ValueError('Unverified forecasts')
    rows = json.loads(path.read_text())
    evidence = {(row['year'], row['round']): row for row in rows}
    if len(rows) != len(evidence):
        raise ValueError('Duplicate forecast origin')
    return evidence, protocol['sources']


def future_gains(quote, prior, events, rnd, week):
    # A common reference portfolio removes policy-specific differences in reserves.
    # Rebuild it at today's prices and hold it fixed for each future opportunity.
    anchor = chip_strategy(week, [], 0., 2, rounds_left=1, played=0)['baseline']
    state = dict(current=anchor['drivers'] + anchor['constructors'], bank=anchor['next_bank'],
                 free_transfers=2, used=[], played=rnd)
    return [opportunities(view(quote, prior, events[n], dict(state, rounds_left=len(events)-n+1), {}))
            for n in range(rnd+1, len(events)+1)]


def choose(weeks, state, prior, last, reference, future, rules):
    base, residuals, _ = reference
    centers = {a['code']: a['points'] for a in base['drivers']}
    first = weeks[0]
    draws, clipped = {}, {}
    for a in first['drivers'] + first['constructors']:
        code = a['code']
        if code in centers and code in residuals:
            draws[code] = [a['points'] + x - centers[code] for x in residuals[code]]
        protection = mean([0.] + [r[code]['protection'] for r in prior[-12:] if code in r])
        clipped[code] = max(0., a['points'] + protection)
    missing = sorted(set(state['current']) - clipped.keys())
    inactive = [dict(code=c, price=last[c], points=-10000.) for c in missing]
    pool = dict(first, drivers=first['drivers'] + inactive)
    draws.update({c: [-10000.] * 12 for c in missing})
    report = chip_strategy(pool, **state, draws=draws, clipped=None if missing else clipped)
    plan = plan_calendar(report, future)
    chip = plan['recommended']
    steps = []
    # Keep the exact chip-specific optimiser for chip rounds, initial draft and
    # forced exits. Both horizons use the same planner on ordinary rounds.
    if not chip and state['current'] and not missing:
        steps = plan_rolling(weeks, state['current'], state['bank'], state['free_transfers'],
                             rules=rules, triple_available=False, rounds_left=state['rounds_left'])['steps']
        step = steps[0]
        owned = set(step['assets'])
        report['baseline'] = dict(report['baseline'],
            drivers=[a['code'] for a in first['drivers'] if a['code'] in owned],
            constructors=[a['code'] for a in first['constructors'] if a['code'] in owned],
            boost=step['boost'], transfers_in=step['transfers_in'], transfers_out=step['transfers_out'],
            transfers=len(step['transfers_in']), penalty=step['transfer_penalty'],
            cost=round(report['baseline']['budget'] - step['bank'], 6), expected_net=step['expected_points'],
            next_bank=step['bank'], next_free=step['next_free'])
    lineup = report['baseline'] if not chip else next(
        x['lineup'] for x in report['alternatives'] if x['chip'] == chip)
    return report, dict(plan=plan, lineup=lineup, missing=missing, rolling_steps=steps)


def replay(year, root):
    evidence, sources = archive(root)
    data, market, source = read_market(Path.cwd(), year)
    previous, old, before = read_market(Path.cwd(), year-1)
    if source != sources[str(year)] or before != sources[str(year-1)]:
        raise ValueError('Market archive changed')
    rules = fantasy_scoring_for_season(year)['team']
    prior = [outcomes(previous, n, active(old[n])) for n in sorted(old)]
    events = {int(e['roundNumber']): e for e in data['races']}
    states = {name: dict(current=[], bank=0., free_transfers=2, played=0, rounds_left=len(events), used=[])
              for name in POLICIES}
    records, last = [], {}
    for rnd, event in sorted(events.items()):
        field = active(market[rnd])
        quote = [{k: a[k] for k in ('season','round','asset_id','asset_type','code','price')} for a in field]
        calendar = [{k: events[n][k] for k in ('name','sprint')} for n in range(rnd, min(rnd+3,len(events)+1))]
        item = evidence.get((year, rnd))
        history = [a for r in prior for a in r.values()]
        models = estimates(quote, history, calendar, item, arms=ARMS)
        reference = form(quote, prior, calendar[0])
        models['form'] = [reference[0], *models['control'][1:]]
        future = future_gains(quote, prior, events, rnd, reference[0])
        decisions = {name: choose(models[arm][:width], states[name], prior, last, reference, future, rules)
                     for name, (arm,width) in POLICIES.items()}
        last.update({a['code']: a['price'] for a in quote})
        for report, row in decisions.values():
            row['fix'] = None
            hurdle = row['plan']['post_q_hurdle']
            if hurdle is not None:
                fix = after_qualifying(dict(report, rounds_left=1), event, field, prior, last)
                if fix and fix['expected_gain_remaining'] > hurdle:
                    row['fix'] = dict(fix, reserve=hurdle)
        result = outcomes(data, rnd, field)
        actual = {c:a['actual_points'] for c,a in result.items()}
        protected = {c:actual[c]+a['protection'] for c,a in result.items()}
        race = {c:a['race_points'] for c,a in result.items()}
        for name, (report, row) in decisions.items():
            score = settle(report, row['plan']['recommended'], actual, no_negative=protected,
                           fix=row['fix'], remaining_actual=race)
            records.append(dict(year=year, round=rnd, event=event['name'], policy=name,
                                timing=item['timing'] if item else 'missing', start=states[name],
                                chip=score['chip'], end=score['next_week'], net=score['net'], **row))
            states[name] = score['next_week']
        prior.append(result)
        print(year, rnd, flush=True)
    return records


def run(root, output):
    _, sources = archive(root)
    with ProcessPoolExecutor(3) as pool:
        rows = [row for season in pool.map(replay, (2024,2025,2026), [root]*3) for row in season]
    frame = pd.DataFrame(rows)
    scores = frame.pivot(index=['year','round','event','timing'], columns='policy', values='net')
    if scores.isna().any().any() or frame.dropna(subset=['chip']).duplicated(['year','policy','chip']).any():
        raise ValueError('Incomplete pairs or reused chip')
    scores['projection'] = scores.direct_1 - scores.control_1
    scores['planning'] = scores.control_3 - scores.control_1
    scores['joint'] = scores.direct_3 - scores.control_1
    scores['interaction'] = scores.joint - scores.planning - scores.projection
    scores['direct_vs_form_3'] = scores.direct_3 - scores.form_3
    annual = scores.groupby(level='year').sum()
    files = [Path(__file__), root/'forecasts.json', root/'protocol.json',
             *[Path('scripts')/(s+'.py') for s in ('dynamic_chips','six_chip_replay','joint_replay',
                'sprint_fantasy_backtest','fantasy_horizon_replay')],
             *[Path('src')/(s+'.py') for s in ('fantasy_chip_strategy','fantasy_chip_calendar',
                'fantasy_season_policy','fantasy_rolling','fantasy_prices','fantasy_team','model_config')]]
    payload = json.dumps(dict(activated=False, sources=sources, hashes={str(p): digest(p) for p in files},
                              decisions=rows), indent=2, allow_nan=False)
    output.mkdir(parents=True, exist_ok=False)
    scores.to_csv(output/'events.csv')
    annual.to_csv(output/'annual.csv')
    (output/'replay.json').write_text(payload)
    print(annual.to_string(), scores.sum(), sep='\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    run(args.root, args.output)

