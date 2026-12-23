"""Keep form-based dynamic chip scheduling and change ordinary transfers only."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

import pandas as pd

from scripts import dynamic_chips as d
from scripts import unified_hybrid as h

REFERENCE = Path('outputs/dynamic_chips/r1/replay.json')
PIN = 'fe55e932036c92b8eaac9219de2c0d91449577d3575c3cfb18b54d6f0daf3c12'
POLICIES = ('dynamic', 'hybrid_boost', 'form_boost', 'agree', 'buffer')


def score(pick, values):
    return sum(values[c] for c in pick['drivers'] + pick['constructors'] + [pick['boost']]) + pick['penalty']


def boosted(pick, points):
    result = dict(pick, boost=max(pick['drivers'], key=points.get))
    return dict(result, expected_net=round(score(result, points), 6))


def guarded(policy, proposal, keep, form, direct):
    if policy not in ('agree', 'buffer'):
        raise ValueError('Unknown guard')
    margin = min(score(proposal, model)-score(keep, model) for model in (form, direct))
    return (proposal if margin > (10 if policy == 'buffer' else 0) + 1e-8 else keep), margin


def points(week):
    return {a['code']:a['points'] for a in week['drivers'] + week['constructors']}


def options(report, state, form, direct, equal):
    mix = points(equal)
    baseline = report['baseline']
    hybrid = d.chip_strategy(equal, **state)['baseline']
    held = set(state['current'])
    hold = dict(baseline, drivers=[a['code'] for a in equal['drivers'] if a['code'] in held],
                constructors=[a['code'] for a in equal['constructors'] if a['code'] in held],
                penalty=0, transfers=0, transfers_in=[], transfers_out=[],
                next_free=2+int(state['free_transfers']>0), next_bank=state['bank'],
                cost=round(baseline['budget']-state['bank'],6))
    keep = boosted(hold, mix)
    return dict(hybrid_boost=(boosted(baseline,mix), None), form_boost=(boosted(hybrid,form), None),
                **{p: guarded(p,hybrid,keep,form,direct) for p in ('agree','buffer')})


def replay(year):
    forecasts, sources = h.u.archive(h.ROOT)
    data, market, source = d.read_market(Path.cwd(), year)
    previous, old, before = d.read_market(Path.cwd(), year-1)
    if source != sources[str(year)] or before != sources[str(year-1)]:
        raise ValueError('Changed market')
    prior = [d.outcomes(previous,n,d.active(old[n])) for n in sorted(old)]
    events = {int(e['roundNumber']):e for e in data['races']}
    states = {p:dict(current=[],bank=0.,free_transfers=2,played=0,rounds_left=len(events),used=[])
              for p in POLICIES}
    rows, last = [], {}
    for rnd,event in sorted(events.items()):
        field = d.active(market[rnd])
        quote = [{k:a[k] for k in ('season','round','asset_id','asset_type','code','price')} for a in field]
        item = forecasts.get((year,rnd))
        timing = item['timing'] if item else 'missing'
        prices = {a['code']:a['price'] for a in quote}
        if timing == 'timed':
            plans = h.u.estimates(quote,[a for r in prior for a in r.values()],
                                  [dict(name=event['name'],sprint=event['sprint'])],item,arms=h.u.ARMS)
            direct = points(plans['control'][0])
            equal = plans['direct'][0]
            form = points(d.estimates(quote, prior, event)[0])
            if any(abs(v-(form[c]+direct[c])/2)>1e-7 for c,v in points(equal).items()):
                raise ValueError('Mismatch in equal split')
        cache, choices = {}, {}
        for policy,state in states.items():
            key = json.dumps(state, sort_keys=True)
            if key not in cache:
                report = d.view(quote,prior,event,state,last)
                plan = d.calendar(report,quote,prior,events,rnd,state,last)
                eligible = (timing == 'timed' and state['current'] and not plan['recommended']
                            and set(state['current']) <= prices.keys())
                alternatives = options(report,state,form,direct,equal) if eligible else {}
                cache[key] = report,plan,alternatives
            report,plan,alternatives = cache[key]
            pick, margin = alternatives.get(policy,(report['baseline'],None))
            choices[policy] = dict(report,baseline=pick),plan,margin,bool(alternatives)
        last.update(prices)
        fixes = {}
        for p,(report,plan,_,_) in choices.items():
            fix = None
            if plan['post_q_hurdle'] is not None:
                fix = d.after_qualifying(dict(report,rounds_left=1),event,field,prior,last)
                if fix:
                    fix['reserve'] = plan['post_q_hurdle']
                    if fix['expected_gain_remaining'] <= fix['reserve']:
                        fix = None
            fixes[p] = fix
        labels = d.outcomes(data,rnd,field)
        actual = {c:a['actual_points'] for c,a in labels.items()}
        protected = {c:actual[c]+a['protection'] for c,a in labels.items()}
        race = {c:a['race_points'] for c,a in labels.items()}
        for p,(report,plan,margin,eligible) in choices.items():
            chip = plan['recommended']
            result = d.settle(report,chip,actual,no_negative=protected,fix=fixes[p],remaining_actual=race)
            lineup = report['baseline'] if not chip else next(a['lineup'] for a in report['alternatives']
                                                              if a['chip']==chip)
            rows.append(dict(year=year,round=rnd,event=event['name'],timing=timing,policy=p,
                             start=states[p],end=result['next_week'],lineup=lineup,net=result['net'],
                             plan=plan,chip=result['chip'],fix=fixes[p],margin=margin,eligible=eligible))
            states[p] = result['next_week']
        prior.append(labels)
    return rows


def run(output):
    files = {REFERENCE:PIN,h.ROOT/'forecasts.json':h.PINS[h.ROOT/'forecasts.json']}
    for path,pin in files.items():
        if h.u.digest(path)!=pin:
            raise ValueError('Evidence drift')
    with ProcessPoolExecutor(3) as pool:
        rows = [row for season in pool.map(replay,(2024,2025,2026)) for row in season]
    reference = json.loads(REFERENCE.read_text())['decisions']
    for a,b in zip([r for r in rows if r['policy']=='dynamic'],
                   [r for r in reference if r['policy']=='dynamic'],strict=True):
        if any(a[k]!=v for k,v in b.items()):
            raise ValueError(f"Dynamic drift {a['year']} {a['round']}")
    df = pd.DataFrame(rows)
    scores = df.pivot(index=['year','round','event','timing'],columns='policy',values='net')
    if scores.isna().any().any() or df.dropna(subset=['chip']).duplicated(['policy','year','chip']).any():
        raise ValueError('Incomplete or invalid path')
    annual = scores.groupby(level='year').sum()
    output.mkdir(parents=True,exist_ok=False)
    annual.to_csv(output/'annual.csv')
    scores.to_csv(output/'events.csv')
    hashes = {str(f):h.u.digest(f) for f in [*files,Path(__file__),Path(d.__file__),Path(h.u.__file__),
                                            Path('scripts/six_chip_replay.py'),Path('src/fantasy_chip_strategy.py')]}
    (output/'replay.json').write_text(json.dumps(dict(activated=False,hashes=hashes,decisions=rows),
                                                  allow_nan=False))
    print(annual.to_string(),annual.sum(),sep='\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    run(parser.parse_args().output)
