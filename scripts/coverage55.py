"""Separate frozen driver forecast extension of the adaptive Fantasy replay."""
import argparse
import csv
from datetime import datetime, timedelta
from functools import partial
import json
from math import isfinite
from pathlib import Path

from scripts import hybrid_dynamic as engine
from scripts.audit_fantasy_2026 import archive, audit
from scripts.dynamic_sensitivity import ADAPTIVE, PIN
from scripts.fix_challenge import threshold

REPORT = Path('outputs/expanded_history/check01/report.json')
REPORT_HASH = 'ae406fe14c5abb7fe2290fb06f6efe8dd58c1bfd5e277973de02fbbd1557ee9d'
WEIGHTS = {'coverage_control': 0, 'coverage_half': .5, 'coverage_full': 1}


def eligible(manifest, event, lock):
    context = manifest['context']
    if (manifest['category'] != 'prospective' or context['year'] != 2026
            or context['round'] != int(event['roundNumber']) or context['event'] != event['name']
            or context['session'] not in ('PRE', 'FP1', 'FP2', 'FP3') or event['sprint']):
        return False
    return (datetime.fromisoformat(context['data_cutoff_utc'])
            <= datetime.fromisoformat(manifest['created_at_utc']) < lock)


def coverage():
    if engine.u.digest(REPORT) != REPORT_HASH or engine.u.digest(ADAPTIVE/'forecasts.json') != PIN:
        raise ValueError('Reference changed')
    skipped = {r['round']: r['reason'] for r in json.loads(REPORT.read_bytes())['skipped']
               if r['year'] == 2026}
    origins, _ = engine.u.archive(ADAPTIVE)
    raw = archive()
    manifests = [(path, json.loads(path.read_bytes()))
                 for path in Path('outputs/app_runs').glob('*/frozen/manifest.json')]
    rows, extra = [], {}
    for event in raw['races']:
        n = int(event['roundNumber'])
        start = event['start_times']['sprint' if event['sprint'] else 'qualifying']
        lock = datetime.fromisoformat(start) - timedelta(minutes=15)
        status = origins.get((2026,n), {}).get('timing','missing')
        row = dict(round=n, event=event['name'], proxy=lock.isoformat(), timing=status,
                   exclusion=skipped.get(n,''), supplemental='', created='', manifest='', sha256='')
        rows.append(row)
        if status == 'timed' or event['sprint']:
            continue
        drivers = raw['seasonResult']['raceResults'][str(n)]['drivers']
        active = {d['abbreviation'] for d in drivers if d['isActive']}
        candidates = [(path, m) for path, m in manifests if eligible(m,event,lock)]
        for path, m in sorted(candidates, key=lambda pair: datetime.fromisoformat(pair[1]['created_at_utc']),
                              reverse=True):
            file = path.parent/'simulation_summary.csv'
            if engine.u.digest(file) != m['files']['simulation_summary.csv']:
                raise ValueError('Frozen driver summary changed')
            with file.open(encoding='utf-8-sig') as stream:
                records = list(csv.DictReader(stream))
            if not records or not all(r.get('avg_fantasy_points') for r in records):
                row['exclusion'] = 'Frozen race forecast lacks Fantasy points'
                continue
            points = {r['Driver']: float(r['avg_fantasy_points']) for r in records}
            if len(records) != len(active) or set(points) != active or not all(map(isfinite, points.values())):
                raise ValueError('Unmatched driver summary')
            row.update(supplemental=m['context']['session'], created=m['created_at_utc'],
                       manifest=str(path), sha256=engine.u.digest(path))
            extra[n] = points
            break
    return rows, extra


def choose(policy, state, boost, quote, prior, events, rnd, last, models, reference, rules,
           *, planner=None, extra):
    weight = WEIGHTS[policy]
    supplement = weight and rnd in extra and models is None
    if supplement:
        calendar = [{k:events[n][k] for k in ('name','sprint')}
                    for n in range(rnd,min(rnd+3,len(events)+1))]
        reference = engine.u.form(quote, prior, calendar[0])
        base = reference[0]
        weeks = engine.u.estimates(quote, [a for r in prior for a in r.values()], calendar, None,
                                   arms=('control',))['control']
        def blend(w):
            drivers = [dict(a, points=(1-w)*a['points'] + w*extra[rnd][a['code']])
                       for a in base['drivers']]
            return [dict(base, drivers=drivers), *weeks[1:]]
        models = dict(equal=blend(weight), direct=blend(1), form=blend(0))
    report, row = engine.choose('opening_3', state, boost, quote, prior, events, rnd, last,
                                models, reference, rules)
    if supplement:
        row['source'] = 'frozen_' + row['source']
    return report, row


def run(output):
    report, extra = coverage()
    rows = engine.replay(2026, archive=ADAPTIVE, planners=dict.fromkeys(WEIGHTS),
                         chooser=partial(choose,extra=extra),
                         fix_threshold=lambda p,h,n: threshold('fix_buffer',h,n))
    scores = {k:audit([r for r in rows if r['policy']==k])[-1]['cumulative'] for k in WEIGHTS}
    if scores['coverage_control'] != 5432:
        raise ValueError('Control drift')
    output.mkdir(parents=True,exist_ok=False)
    with (output/'coverage.csv').open('x',newline='',encoding='utf-8-sig') as stream:
        writer = csv.DictWriter(stream,fieldnames=report[0])
        writer.writeheader()
        writer.writerows(report)
    (output/'replay.json').write_text(json.dumps(dict(activated=False, scores=scores,
        decisions=rows), allow_nan=False, indent=2))
    print(list(extra),scores)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    run(parser.parse_args().output)
