"""Use empirical Bayes only for initial squad selection, before current form exists."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

from scripts import eb55 as eb

POLICIES = ('draft_control', 'draft_plain', 'draft_robust', 'draft_season')


def choose(policy, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner):
    mode = policy.replace('draft_', 'eb_') if not state['played'] else 'eb_control'
    return eb.choose(mode, state, boost, quote, prior, events, rnd, last, models, reference, rules)


def replay(year):
    return eb.engine.replay(year, archive=eb.ADAPTIVE, planners=dict.fromkeys(POLICIES),
                            chooser=choose, fix_threshold=lambda p,h,n: eb.threshold('fix_buffer', h, n))


def run(output):
    if eb.engine.u.digest(eb.BASE) != eb.BASE_PIN or eb.engine.u.digest(eb.ADAPTIVE/'forecasts.json') != eb.PIN:
        raise ValueError('Archive drift')
    with ProcessPoolExecutor(3) as pool:
        rows = [r for season in pool.map(replay, (2026,2025,2024)) for r in season]
    expected = [dict(r, policy='draft_control') for r in json.loads(eb.BASE.read_bytes())['decisions']
                if r['policy']=='fix_buffer']
    if expected != [r for r in rows if r['policy']=='draft_control']:
        raise ValueError('Control mismatch')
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
