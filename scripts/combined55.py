"""Cross the plain opening draft with the three independent research branches."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

from scripts import claude_risk55 as risk, eb55 as eb, weight55, coverage55

POLICIES = ('combo_control', *risk.POLICIES, 'combo_joint', 'combo_extra', 'combo_all')


def season(year):
    weights = weight55.train()
    _, extra = coverage55.coverage()

    def choose(policy, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner):
        args = (state, boost, quote, prior, events, rnd, last, models, reference, rules)
        if policy in risk.POLICIES:
            return risk.choose(policy, *args)
        if policy != 'combo_control':
            if not state['played']:
                return eb.choose('eb_plain', *args)
            if models and policy in ('combo_joint', 'combo_all'):
                return weight55.choose(year, weights, 'weight_joint', *args)
            if year == 2026 and rnd in extra and policy in ('combo_extra', 'combo_all'):
                return coverage55.choose('coverage_half', *args, extra=extra)
        return eb.engine.choose('opening_3', *args)

    return eb.engine.replay(year, archive=eb.ADAPTIVE, planners=dict.fromkeys(POLICIES), chooser=choose,
                            fix_threshold=lambda p,h,n: eb.threshold('fix_buffer',h,n))


def run(output):
    if any(eb.engine.u.digest(p) != pin for p,pin in weight55.PINS.items()):
        raise ValueError('Input changed')
    with ProcessPoolExecutor(3) as pool:
        rows = [r for part in pool.map(season, (2026,2025,2024)) for r in part]
    expected = [dict(r,policy='combo_control') for r in json.loads(eb.BASE.read_bytes())['decisions']
                if r['policy']=='fix_buffer']
    if expected != [r for r in rows if r['policy']=='combo_control']:
        raise ValueError('Control drift')
    for policy in POLICIES:
        path = [r for r in rows if r['policy']==policy]
        eb.audit([r for r in path if r['year']==2026])
        print(policy, [sum(r['net'] for r in path if r['year']==yr) for yr in (2024,2025,2026)])
    output.mkdir(exist_ok=False, parents=True)
    (output/'replay.json').write_text(json.dumps(dict(activated=False, decisions=rows,
        baseline=eb.BASE_PIN, forecasts=eb.PIN), allow_nan=False, indent=2), encoding='utf8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    run(parser.parse_args().output)
