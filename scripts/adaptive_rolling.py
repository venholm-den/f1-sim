"""Evaluate historical pre-lock model selections on linked three-round plans."""
import argparse
import json
from pathlib import Path

import pandas as pd

from scripts.joint_replay import (active, digest, estimates, fantasy_scoring_for_season, plan_rolling,
                                  read_market, score, starting_team)

POLICIES = ('control', 'combined', 'format_only', 'adaptive')


def select_arms(item, choices):
    if not item or item['timing'] != 'timed':
        return {p: 'form' for p in POLICIES}
    key = (item['year'], item['round'], item['event'], item['stage'], item['format'])
    arms = choices[key]
    if (set(arms) != set(POLICIES) or arms['control'] != 'control' or arms['combined'] != 'combined'
            or not set(arms.values()) <= {'control', 'combined'}):
        raise ValueError('Unmatched model selections')
    return arms


def replay(year, evidence, choices, reset_on_exit):
    payload, market, source = read_market(Path.cwd(), year)
    _, previous, prior_source = read_market(Path.cwd(), year-1)
    history = [r for n in sorted(previous) for r in active(previous[n])]
    calendar = {int(e['roundNumber']): e for e in payload['races']}
    rules = fantasy_scoring_for_season(year)['team']
    states, used, rows = {}, set(), []
    for rnd in range(1, len(calendar)+1):
        quote = active(market[rnd])
        if rnd < 4:
            history.extend(quote)
            continue
        item = evidence.get((year, rnd))
        arms = select_arms(item, choices)
        events = [calendar[n] for n in range(rnd, rnd+3) if n in calendar]
        forecasts = estimates(quote, history, events, item)
        codes = {a['code'] for a in quote}
        if reset_on_exit:
            # Fix the reset calendar independently of which policies enter the comparison.
            reset = not states or bool({a['code'] for a in active(market[rnd-1])} - codes)
        else:
            reset = not states or any(not set(s['assets']) <= codes for s in states.values())
        if reset:
            recent = [a for a in history if a['season']==year and a['round']>=rnd-3]
            start = starting_team(quote, recent, rules)
            states = {p:dict(assets=start['current'],bank=start['bank'],next_free=rules['free_transfers'])
                      for p in POLICIES}
        # Identical inputs have identical actions, even when policy names differ.
        cache = {}
        for policy in POLICIES:
            arm = arms[policy]
            held = states[policy]
            key = (arm, tuple(held['assets']), held['bank'], held['next_free'], policy not in used)
            if key not in cache:
                path = plan_rolling(forecasts['control' if arm == 'form' else arm],
                                    held['assets'], held['bank'], held['next_free'], rules=rules,
                                    triple_available=policy not in used, rounds_left=len(calendar)-rnd+1)
                cache[key] = path['steps'][0]
            step = states[policy] = cache[key]
            if step['triple']:
                used.add(policy)
            points = score(step, {a['code']:a['actual_points'] for a in quote})
            rows.append(dict(year=year, policy=policy, arm=arm, reset=reset, net=points, **step))
        history.extend(quote)
    return rows, [source,prior_source]


def run(output, reset_on_exit=False):
    root = Path('outputs/joint_replay/r1')
    forecasts = root/'forecasts.json'
    if digest(forecasts) != json.loads((root/'protocol.json').read_text())['forecasts']:
        raise ValueError('Unexpected forecast file')
    evidence = {(a['year'],a['round']):a for a in json.loads(forecasts.read_text())}
    path = Path('outputs/adaptive_models/r1/choices.csv')
    fields = ['year','round','event','stage','format']
    df = pd.read_csv(path, usecols=fields+['selector','arm','objective','timing'])
    df = df[df.objective.eq('Paid transfers allowed') & df.timing.eq('timed')]
    if df.duplicated(fields+['selector']).any():
        raise ValueError('Duplicate selections')
    choices = {key:dict(zip(g.selector,g.arm)) for key,g in df.groupby(fields)}
    rows, sources = [], {}
    for year in (2024,2025,2026):
        decisions, sources[year] = replay(year, evidence, choices, reset_on_exit)
        rows.extend(decisions)
    frame = pd.DataFrame(rows)
    table = frame.pivot(index=['year','round'], columns='policy', values='net')
    annual = table.groupby(level='year').sum()
    output.mkdir(parents=True, exist_ok=False)
    table.to_csv(output/'weekends.csv')
    annual.to_csv(output/'annual.csv')
    files = [Path(__file__), path, forecasts, Path('scripts/joint_replay.py'), Path('src/fantasy_rolling.py')]
    manifest = dict(activated=False, reset_on_exit=reset_on_exit, sources=sources, hashes={str(p):digest(p) for p in files}, decisions=rows)
    (output/'report.json').write_text(json.dumps(manifest, allow_nan=False, indent=2))
    print(annual)
    print(frame.groupby(['policy','arm']).size())
    print(frame.groupby('policy').reset.sum())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--reset-on-exit', action='store_true')
    args = parser.parse_args()
    run(args.output, args.reset_on_exit)
