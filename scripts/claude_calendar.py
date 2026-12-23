"""Replay Claude's three fixed calendar adjustments against adaptive opening."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
from pathlib import Path

from scripts import hybrid_dynamic as engine
from scripts.dynamic_sensitivity import ADAPTIVE, PIN
from scripts.audit_fantasy_2026 import audit

BASE = Path('outputs/dynamic_sensitivity/r1/replay.json')
BASE_PIN = '1f3b601dde27931e90cf318d732f53ce77c0c6982ea0c32dbe8d72efbc67dead'
CONTROL = 'adaptive_opening_3'
# wildcard decay, other decay, sprint premiums (Limitless/Triple, No Negative,
# Autopilot), uncertainty deduction per square root of weeks ahead
SETTINGS = {
    'claude_mild': (.98, .99, .05, .05, .02, 0.),
    'claude_balanced': (.95, .97, .10, .08, .03, .5),
    'claude_aggressive': (.92, .95, .15, .12, .05, 1.),
}


def adjust(gains, weeks, sprint, setting):
    wildcard, other, power, protection, auto, penalty = setting
    premiums = dict(limitless=power, triple_boost=power, no_negative=protection,
                    autopilot=auto, wildcard=0.)
    result = gains.copy()
    for chip, gain in gains.items():
        if chip == 'final_fix':
            continue
        decay = wildcard if chip == 'wildcard' else other
        bonus = premiums[chip] if sprint else 0.
        result[chip] = max(0., gain * decay**weeks * (1 + bonus) - penalty * weeks**.5)
    return result


def calendar(setting, report, quote, prior, events, rnd, state, last):
    plan = engine.d.calendar(report, quote, prior, events, rnd, state, last)
    if state['rounds_left'] <= len(set(engine.d.CHIPS) - set(state['used'])):
        return plan
    now, *later = plan['gains']
    future = [adjust(row, h, events[rnd+h]['sprint'], setting)
              for h, row in enumerate(later, 1)]
    return dict(engine.d.plan_calendar(report, future), gains=[now, *future])


def buffer(policy, hurdle, remaining):
    if policy.endswith('_buffer') and hurdle is not None:
        return hurdle + 5
    return hurdle


def season(year):
    planners = {CONTROL: None, **{k: partial(calendar, v) for k, v in SETTINGS.items()}}
    planners.update({k + '_buffer': planners[k] for k in SETTINGS})
    rows = engine.replay(year, archive=ADAPTIVE, planners=planners, fix_threshold=buffer)
    for row in rows:
        if not row['policy'].endswith('_buffer'):
            del row['exercise_threshold']
    return rows


def run(output):
    for path, pin in ((BASE, BASE_PIN), (ADAPTIVE/'forecasts.json', PIN)):
        if engine.u.digest(path) != pin:
            raise ValueError(f'Archive changed: {path}')
    expected = [r for r in json.loads(BASE.read_bytes())['decisions'] if r['policy'] == CONTROL]
    with ProcessPoolExecutor(3) as pool:
        rows = [r for part in pool.map(season, (2026, 2025, 2024)) for r in part]
    if [r for r in rows if r['policy'] == CONTROL] != expected:
        raise ValueError('Adaptive control changed')
    for policy in sorted({r["policy"] for r in rows}):
        track = [r for r in rows if r['policy'] == policy]
        checked = audit([r for r in track if r['year'] == 2026])
        print(policy, [sum(r['net'] for r in track if r['year'] == y) for y in (2024, 2025)],
              checked[-1]['cumulative'])
    output.mkdir(exist_ok=False, parents=True)
    (output/'replay.json').write_text(json.dumps(dict(activated=False, settings=SETTINGS,
        archive=PIN, baseline=BASE_PIN, decisions=rows), allow_nan=False, indent=2), encoding='utf8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    run(parser.parse_args().output)
