"""Offline paired evaluation of Claude Code's strategy modules."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from functools import partial
from importlib import import_module
import json
from pathlib import Path

from scripts import eb55 as eb, weight55
from scripts.audit_fantasy_2026 import audit

engine = eb.engine
BASE = Path('outputs/combined55/r1/replay.json')
PIN = '229e5606a55f428bf1d85640d46a4269b157c299cebb6dd758ce301fc279cd16'
CONTROL = 'combo_joint'
FAMILIES = ('form', 'calendar', 'boost', 'move')


def plan(module, policy, report, quote, prior, events, rnd, state, last):
    base = engine.d.calendar(report, quote, prior, events, rnd, state, last)
    now, *future = base['gains']
    adjusted = module.adjust(policy, deepcopy(future), events, rnd, state)
    for old, new in zip(future, adjusted, strict=True):
        if set(old)!=set(new) or old.get('final_fix')!=new.get('final_fix'):
            raise ValueError('Changed chip availability or Final Fix')
    return dict(engine.d.plan_calendar(report, adjusted), gains=[now, *adjusted])


def joint(models, weights, year, rnd):
    if not models:
        return None
    updated = deepcopy(models)
    for kind in ('drivers', 'constructors'):
        direct, form = [{a['code']:a['points'] for a in models[k][0][kind]} for k in ('direct','form')]
        for asset in updated['equal'][0][kind]:
            c = asset['code']
            w = weights['weight_joint', year, rnd, kind, c]
            asset['points'] = (1-w)*form[c] + w*direct[c]
    return updated


def season(family, year, *, module=None, calendar_policies=()):
    module = module or import_module('scripts.cc57_' + family)
    weights = weight55.train()
    cache = {}

    def choose(policy, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner):
        args = (state, boost, quote, prior, events, rnd, last, models, reference, rules)
        if not state['played']:
            return eb.choose('eb_plain', *args)
        active = policy != CONTROL
        sprint = events[rnd]['sprint']
        custom = (active and family == 'calendar') or policy in calendar_policies
        adjust = partial(plan, module, policy) if custom else None
        if active and family == 'form' and not models:
            ref = engine.d.estimates(quote, prior, events[rnd])
            week = module.project(policy, ref[0], quote, prior, sprint)
            report = engine.hybrid_report(week, state, prior, last, ref)
            calendar = (adjust or engine.d.calendar)(report, quote, prior, events, rnd, state, last)
            chip = calendar['recommended']
            team = report['baseline'] if not chip else next(
                a['lineup'] for a in report['alternatives'] if a['chip']==chip)
            return report, dict(plan=calendar, lineup=team, source=policy, projection=week)
        models = joint(models, weights, year, rnd)
        key = (rnd, json.dumps(state, sort_keys=True), boost, policy if custom else None)
        if key not in cache:
            cache[key] = engine.choose('opening_3', state, boost, quote, prior, events, rnd, last,
                                       models, reference, rules, planner=adjust)
        report, row = deepcopy(cache[key])
        if not active or family not in ('move','boost') or row['plan']['recommended']:
            return report, row
        week = models['equal'][0] if models else engine.d.estimates(quote, prior, events[rnd])[0]
        old = row['lineup']
        if family == 'boost':
            selected = module.select(policy, old, week, quote, prior, sprint)
            if selected not in old['drivers']:
                raise ValueError('Ineligible boost')
            scores = {a['code']:a['points'] for a in week['drivers']}
            team = dict(old, boost=selected, expected_net=round(
                old['expected_net'] + scores[selected] - scores[old['boost']], 6))
        elif not models and not set(state['current']) - {a['code'] for a in quote}:
            team = module.choose(policy, week, state, deepcopy(old), quote, prior, sprint)
        else:
            return report, row
        if team != old:
            report['baseline'] = team
            row.update(source=policy, replaced_source=row['source'], lineup=team)
            if 'rolling_steps' in row:
                row['previous_steps'] = row.pop('rolling_steps')
        return report, row

    return engine.replay(year, archive=eb.ADAPTIVE, planners=dict.fromkeys([CONTROL,*module.PARAMS]),
                         chooser=choose, fix_threshold=lambda p,h,n: eb.threshold('fix_buffer', h, n))


def run(family, output):
    if any(engine.u.digest(p)!=v for p,v in {**weight55.PINS, BASE:PIN}.items()):
        raise ValueError('Input changed')
    with ProcessPoolExecutor(3) as pool:
        rows = [r for part in pool.map(partial(season,family), (2026,2025,2024)) for r in part]
    expected = [r for r in json.loads(BASE.read_bytes())['decisions'] if r['policy']==CONTROL]
    if expected != [r for r in rows if r['policy']==CONTROL]:
        raise ValueError('Control drift')
    for name in sorted({r['policy'] for r in rows}):
        path = [r for r in rows if r['policy']==name]
        audit([r for r in path if r['year']==2026])
        print(name, [sum(r['net'] for r in path if r['year']==y) for y in (2024,2025,2026)])
    files = [BASE, *weight55.PINS, Path(__file__), Path('scripts')/f'cc57_{family}.py']
    hashes = {str(p):engine.u.digest(p) for p in files}
    output.mkdir(exist_ok=False,parents=True)
    (output/'replay.json').write_text(json.dumps(dict(activated=False, hashes=hashes, decisions=rows),
                                                 allow_nan=False, indent=2),encoding='utf8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('family',choices=FAMILIES)
    parser.add_argument('output',type=Path)
    opts = parser.parse_args()
    run(opts.family, opts.output)
