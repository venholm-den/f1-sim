"""Independently settle the 2026 challengers and check opening asset accuracy."""
import argparse
import json
from pathlib import Path

import pandas as pd

from scripts import coverage55, eb55 as eb
from scripts.audit_fantasy_2026 import audit

FAMILIES = ('draft55','eb55','portfolio55','weight55','coverage55','combined55')


def opening(rows):
    records = []
    for year in (2024, 2025, 2026):
        data, market, _ = eb.engine.d.read_market(Path.cwd(),year)
        before, old, _ = eb.engine.d.read_market(Path.cwd(),year-1)
        past = [eb.engine.d.outcomes(before,n,eb.engine.d.active(old[n])) for n in sorted(old)]
        field = eb.engine.d.active(market[1])
        quote = [{k:a[k] for k in ('season','round','asset_id','asset_type','code','price')} for a in field]
        base = eb.engine.d.estimates(quote, past, data['races'][0])[0]
        actual = {a['code']:a['actual_points'] for a in field}
        for name in ('draft_plain','draft_robust','draft_season'):
            path = [r for r in rows if r['policy']==name and r['year']==year]
            if [r['round'] for r in path if 'projection' in r] != [1]:
                raise ValueError('Draft intervention must occur exactly once')
            for kind in ('drivers','constructors'):
                for model, week in ((name, path[0]['projection']), ('control', base)):
                    if model=='control' and name!='draft_plain':
                        continue
                    x = pd.Series({a['code']:a['points'] for a in week[kind]})
                    y = pd.Series([actual[c] for c in x.index], index=x.index)
                    records.append(dict(year=year,kind=kind,model=model,n=len(x),
                                        mae=(x-y).abs().mean(),rank=x.rank().corr(y.rank())))
    return pd.DataFrame(records)


def run(output):
    if eb.engine.u.digest(eb.BASE)!=eb.BASE_PIN:
        raise ValueError('Control changed')
    rows = [r for r in json.loads(eb.BASE.read_bytes())['decisions'] if r['policy']=='fix_buffer']
    base = {(r['year'],r['round']):r for r in rows}
    coverage, _ = coverage55.coverage()
    saved = pd.read_csv('outputs/coverage55/r1/coverage.csv',encoding='utf-8-sig').fillna('')
    if saved.to_dict('records') != coverage:
        raise ValueError('Supplemental manifest drift')
    paths = [Path('outputs')/f/'r1/replay.json' for f in FAMILIES]
    for path in paths:
        matched = set()
        for r in json.loads(path.read_bytes())['decisions']:
            key = r['year'],r['round']
            if r['policy'].endswith('_control'):
                if dict(r,policy='fix_buffer') != base[key]:
                    raise ValueError(f'Control drift in {path}')
                matched.add(key)
            else:
                if r['source'].startswith('frozen_') and (r['year']!=2026 or not coverage[r['round']-1]['sha256']):
                    raise ValueError('Unverified supplemental input')
                rows.append(r)
        if matched != {k for k in base if 'coverage55' not in path.parts or k[0]==2026}:
            raise ValueError('Incomplete control')
    frame = pd.DataFrame(rows)
    scores = frame.pivot(index=['year','round','event','timing'],columns='policy',values='net')
    annual = scores.groupby(level='year').sum(min_count=1).T
    annual['total'] = annual.sum(axis=1,min_count=3)
    annual['vs_control'] = annual[2026]-5432
    annual['vs_target'] = annual[2026]-5500
    annual = annual.sort_values([2026,'total'], ascending=False)
    ledger = []
    for policy in annual.index:
        expected = 23 if policy.startswith('coverage_') else 71
        if scores[policy].count() != expected:
            raise ValueError('Missing path')
        path = [r for r in rows if r['policy']==policy and r['year']==2026]
        for r,entry in zip(path,audit(path),strict=True):
            team = r['lineup']
            ledger.append(dict(policy=policy, **entry, timing=r['timing'], source=r['source'],
                               drivers=' '.join(team['drivers']), constructors=' '.join(team['constructors']),
                               boost=team['boost'], triple=team['triple'], bank=r['end']['bank'],
                               free=r['end']['free_transfers'], fix=json.dumps(r['fix']) if r['fix'] else ''))
    accuracy = opening(rows)
    output.mkdir(parents=True,exist_ok=False)
    accuracy.to_csv(output/'opening.csv',index=False)
    annual.to_csv(output/'annual.csv')
    scores.to_csv(output/'events.csv')
    pd.DataFrame(ledger).to_csv(output/'lineups.csv',index=False,encoding='utf-8-sig')
    (output/'hashes.json').write_text(json.dumps({str(p):eb.engine.u.digest(p) for p in
        [eb.BASE,*paths,Path('outputs/coverage55/r1/coverage.csv')]},indent=2))
    print(annual.to_string())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    run(parser.parse_args().output)
