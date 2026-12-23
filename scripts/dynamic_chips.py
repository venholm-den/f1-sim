"""Replan a season from current prices and prior results, with equal-start controls."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path

import pandas as pd

from scripts.six_chip_replay import (CHIPS, POLICIES, active, after_qualifying, chip_strategy,
                                     estimates, outcomes, read_market, reserved, settle)
from src.fantasy_chip_calendar import opportunities, plan_calendar

CONTROLS = ('none', 'triple', 'all', 'save_both')


def view(quote, prior, event, state, last):
    # Forecast the named circuit as of today's quote. Never revalue at a later observed price.
    week, draws, clipped = estimates(quote, prior, dict(name=event['name'], sprint=event['sprint']))
    missing = sorted(set(state['current']) - {a['code'] for a in quote})
    for c in missing:
        week['drivers'].append(dict(code=c, price=last[c], points=-10000.))
        draws[c] = [-10000.] * 12
    return chip_strategy(week, **state, draws=draws, clipped=None if missing else clipped)


def calendar(report, quote, prior, events, rnd, state, last):
    # Hold the no-chip opening optimum as the common future comparison team.
    base = report['baseline']
    anchor = dict(current=base['drivers'] + base['constructors'], bank=max(0,base['next_bank']),
                  free_transfers=base['next_free'], used=state['used'], played=state['played']+1)
    future = []
    for n in range(rnd+1, len(events)+1):
        if set(state['used']) >= set(CHIPS) - {'final_fix'}:
            future.append(opportunities(dict(anchor, alternatives=[])))
        else:
            later = view(quote, prior, events[n], dict(anchor, rounds_left=len(events)-n+1), last)
            future.append(opportunities(later))
    plan = plan_calendar(report, future)
    return dict(plan, gains=[opportunities(report), *future])


def replay(year):
    data, market, source = read_market(Path.cwd(), year)
    earlier, previous, past_source = read_market(Path.cwd(), year-1)
    prior = [outcomes(earlier, n, active(previous[n])) for n in sorted(previous)]
    events = {int(e['roundNumber']):e for e in data['races']}
    states = {name: dict(current=[], bank=0., free_transfers=2, played=0, rounds_left=len(events),
                         used=sorted(set(CHIPS)-POLICIES.get(name, set(CHIPS))))
              for name in (*CONTROLS, 'dynamic')}
    records, last = [], {}
    for rnd in range(1, len(events)+1):
        event = events[rnd]
        quote = active(market[rnd])
        prices = {a['code']:a['price'] for a in quote}
        planned = {}
        for policy, state in states.items():
            deferred = reserved(policy, event, state)
            report = view(quote, prior, event, dict(state, used=sorted(set(state['used']) | deferred)), last)
            report['used'] = state['used']
            plan = calendar(report, quote, prior, events, rnd, state, last) if policy == 'dynamic' else None
            chip = (plan or report)['recommended']
            planned[policy] = report, plan, chip
        # No opening choice above has seen this round's qualifying or race scores.
        fixes = {}
        for policy, (report, plan, chip) in planned.items():
            fix = None
            if not chip and 'final_fix' not in report['used'] and report['played']:
                # Request the best positive legal swap before applying the calendar opportunity cost.
                check = dict(report, rounds_left=1) if plan else report
                fix = after_qualifying(check, event, quote, prior, {**last, **prices})
                if fix and plan:
                    fix['reserve'] = plan['post_q_hurdle']
                    if fix['expected_gain_remaining'] <= fix['reserve']:
                        fix = None
            fixes[policy] = fix
        field = outcomes(data, rnd, quote)
        actual = {c:a['actual_points'] for c,a in field.items()}
        protected = {c:actual[c]+a['protection'] for c,a in field.items()}
        race = {c:a['race_points'] for c,a in field.items()}
        for policy, (report, plan, chip) in planned.items():
            result = settle(report, chip, actual, no_negative=protected, fix=fixes[policy], remaining_actual=race)
            lineup = report['baseline'] if not chip else next(
                a['lineup'] for a in report['alternatives'] if a['chip']==chip)
            records.append(dict(year=year, round=rnd, event=event['name'], policy=policy, start=states[policy],
                                plan=plan, lineup=lineup, chip=result['chip'], fix=fixes[policy],
                                net=result['net'], end=result['next_week']))
            states[policy] = result['next_week']
        last.update(prices)
        prior.append(field)
        print(year, rnd, flush=True)
    return records, [source, past_source]


def run(output):
    rows, sources = [], {}
    with ProcessPoolExecutor(3) as pool:
        for year, (records, source) in enumerate(pool.map(replay, (2024,2025,2026)), 2024):
            rows.extend(records)
            sources[year] = source
    reference = Path('outputs/six_chip/r2/replay.json')
    before = json.loads(reference.read_text())
    if before['sources'] != {str(k):v for k,v in sources.items()}:
        raise ValueError('Market captures changed')
    old = [a for a in before['decisions'] if a['policy'] in CONTROLS]
    for row, check in zip((r for r in rows if r['policy'] in CONTROLS), old, strict=True):
        if any(row[k] != check[k] for k in ('year','round','policy','start','lineup','chip','fix','net','end')):
            raise ValueError('Historical control drift')
    frame = pd.DataFrame(rows)
    if frame.dropna(subset=['chip']).duplicated(['year','policy','chip']).any():
        raise ValueError('Chip reused')
    totals = frame.pivot_table(index='policy',columns='year',values='net',aggfunc='sum')
    totals['total'] = totals.sum(axis=1)
    files = [Path(__file__), reference, Path('scripts/six_chip_replay.py'), Path('src/fantasy_chip_calendar.py'),
             Path('src/fantasy_chip_strategy.py'), Path('src/fantasy_season_policy.py'),
             Path('scripts/fantasy_horizon_replay.py')]
    hashes = {str(p):sha256(p.read_bytes()).hexdigest() for p in files}
    output.mkdir(parents=True,exist_ok=False)
    totals.to_csv(output/'summary.csv')
    frame[frame.policy.eq('dynamic') & frame.chip.notna()][['year','round','event','chip','net']].to_csv(
        output/'chips.csv',index=False)
    (output/'replay.json').write_text(json.dumps(dict(activated=False, sources=sources, hashes=hashes,
                                                      decisions=rows), indent=2, allow_nan=False))
    print(totals.to_string())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    run(parser.parse_args().output)
