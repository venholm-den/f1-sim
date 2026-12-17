"""Offline season paths with six-chip inventory and separate post-Q decisions."""
import argparse
import hashlib
import json
from datetime import timedelta
from pathlib import Path
from statistics import mean

import pandas as pd

from scripts.fantasy_horizon_replay import active, forecast, read_market
from src.fantasy_chip_strategy import chip_strategy, final_fix_strategy, settle
from src.fantasy_market import instant
from src.fantasy_season_policy import CHIPS

POLICIES = {'none': set(), 'triple': {'triple_boost'}, 'all': set(CHIPS),
            **{'without_' + k: set(CHIPS) - {k} for k in CHIPS}}


SPRINT_RESERVES = {'save_triple': {'triple_boost'}, 'save_limitless': {'limitless'},
                   'save_both': {'triple_boost', 'limitless'}}
POLICIES.update({name: set(CHIPS) for name in SPRINT_RESERVES})


def reserved(policy, event, state):
    """Hold selected chips for Sprint opportunities, releasing them in the last three rounds."""
    if event['sprint'] or state['rounds_left'] <= 3:
        return set()
    return SPRINT_RESERVES.get(policy, set()) - set(state['used'])


def outcomes(payload, rnd, quote):
    raw = payload['seasonResult']['raceResults'][str(rnd)]
    result = {}
    for a in quote:
        item, = [r for r in raw[a['asset_type'] + 's'] if str(r['id']) == a['asset_id']]
        totals = [s['totalPoints'] for s in item['raceResult'].values()]
        protected = sum(v['nnPoints'] for v in totals)
        actual = a['actual_points']
        if sum(v['points'] for v in totals) != actual or protected < max(actual, 0):
            raise ValueError('Inconsistent category totals')
        result[a['code']] = dict(a, protection=protected-actual)
    return result


def estimates(quote, prior, event):
    year, rnd = quote[0]['season'], quote[0]['round']
    if any((a['season'], a['round']) >= (year, rnd) for field in prior for a in field.values()):
        raise ValueError('History crosses lock')
    week, = forecast(quote, [a for field in prior for a in field.values()], [event])
    draws, clipped = {}, {}
    for a in week['drivers'] + week['constructors']:
        code = a['code']
        past = [field[code] for field in prior[-12:] if code in field]
        protection = mean([0.] + [r['protection'] for r in past])
        clipped[code] = max(0, a['points'] + protection)
        if past:
            center = mean(r['actual_points'] for r in past)
            draws[code] = [a['points'] + (field[code]['actual_points'] - center if code in field else 0)
                           for field in prior[-12:]]
    return week, draws, clipped


def after_qualifying(report, event, quote, prior, prices):
    times = event['start_times']
    end = instant(times['qualifying']) + timedelta(hours=2)
    race = instant(times['race'])
    cutoff = race - timedelta(hours=1)
    if end > cutoff or (event['sprint'] and instant(times['sprint']) + timedelta(hours=1) > cutoff):
        return None
    remaining = {}
    for a in quote:
        if a['asset_type'] != 'driver':
            continue
        code, q = a['code'], a['qualifying_points']
        if q is None:
            return None
        previous = [field[code]['race_points'] for field in prior[-5:] if code in field]
        remaining[code] = .5 * mean([a['price']*.75] + previous) + .5 * (2*q + 3)
    for code in set(report['driver_codes']) - remaining.keys():
        remaining[code] = -10000
    return final_fix_strategy(report, prices, remaining, qualifying_end=end,
                              forecast_at=cutoff, as_of=cutoff, race_start=race)


def replay(year):
    data, market, source = read_market(Path.cwd(), year)
    earlier, previous, past_source = read_market(Path.cwd(), year-1)
    prior = [outcomes(earlier, n, active(previous[n])) for n in sorted(previous)]
    events = {int(e['roundNumber']):e for e in data['races']}
    states = {name: dict(current=[], bank=0., free_transfers=2, played=0, rounds_left=len(events),
                         used=sorted(set(CHIPS)-allowed)) for name, allowed in POLICIES.items()}
    records, last = [], {}
    for rnd in range(1,len(events)+1):
        event = events[rnd]
        quote = active(market[rnd])
        week, draws, clipped = estimates(quote, prior, event)
        prices = {a['code']:a['price'] for a in quote}
        for policy, state in states.items():
            # Keep inactive holdings at their last quote solely to charge outgoing transfers.
            missing = sorted(set(state['current']) - prices.keys())
            inactive = [dict(code=c, price=last[c], points=-10000.) for c in missing]
            pool = dict(week, drivers=week['drivers'] + inactive)
            deferred = reserved(policy, event, state)
            available = dict(state, used=sorted(set(state['used']) | deferred))
            report = chip_strategy(pool, **available,
                draws={**draws, **{c:[-10000.]*12 for c in missing}},
                clipped=None if missing else clipped)
            # Deferred chips are still owned after this decision.
            report['used'] = state['used']
            chip = report['recommended']
            fix = None
            if not chip and 'final_fix' not in state['used']:
                fix = after_qualifying(report,event,quote,prior,{**last,**prices})
            field = outcomes(data,rnd,quote)
            actual = {c:a['actual_points'] for c,a in field.items()}
            nn = {c:actual[c]+a['protection'] for c,a in field.items()}
            race = {c:a['race_points'] for c,a in field.items()}
            result = settle(report,chip,actual,no_negative=nn,fix=fix,remaining_actual=race)
            base = settle(report,None,actual)
            states[policy] = result['next_week']
            records.append(dict(year=year, round=rnd, event=event['name'], policy=policy, missing=missing, deferred=sorted(deferred),
                                start=state, lineup=report['selected'], fix=fix, chip=result['chip'],
                                net=result['net'], direct=result['net']-base['net'], end=result['next_week']))
        last.update(prices)
        prior.append(field)
        print(year,rnd,flush=True)
    return records, [source,past_source]


def run(output):
    rows, sources = [], {}
    for year in (2024,2025,2026):
        records, sources[year] = replay(year)
        rows.extend(records)
    frame = pd.DataFrame(rows)
    if frame.dropna(subset=['chip']).duplicated(['year','policy','chip']).any():
        raise ValueError('Chip reused')
    totals = frame.pivot_table(index='policy',columns='year',values='net',aggfunc='sum')
    totals['total'] = totals.sum(axis=1)
    totals['vs_none'] = totals.total - totals.at['none','total']
    totals['vs_all'] = totals.total - totals.at['all','total']
    output.mkdir(parents=True,exist_ok=False)
    totals.to_csv(output/'summary.csv')
    frame[frame.policy.eq('all') & frame.chip.notna()][
        ['year','round','event','chip','net','direct']].to_csv(output/'chips.csv',index=False)
    code = [Path(__file__),Path('src/fantasy_chip_strategy.py'),Path('src/fantasy_season_policy.py'),
            Path('scripts/fantasy_horizon_replay.py')]
    hashes = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in code}
    (output/'replay.json').write_text(json.dumps(dict(activated=False,sources=sources,hashes=hashes,
                                                    decisions=rows),indent=2,allow_nan=False))
    print(totals.to_string())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    run(parser.parse_args().output)
