"""Replan through reconstructed markets with equal starting chip inventories."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pandas as pd

from scripts.fantasy_horizon_replay import read_market, starting_team, active, forecast
from src.fantasy_rolling import plan_rolling
from src.fantasy_prices import projected_prices
from src.model_config import fantasy_scoring_for_season

POLICIES = [(f'{n}_{market}', n, market, True)
            for n in (1, 2, 3, 4, 5)
            for market in (['flat'] if n == 1 else ['flat', 'model'])]
POLICIES += [(f'{n}_no_chip', n, 'flat', False) for n in (1, 5)]


def score(step, actual):
    total = sum(actual[c] for c in step['assets']) + step['transfer_penalty'] + actual[step['boost']]
    if step['triple']:
        total += 2 * actual[step['triple']]
    return total


def replay(root, season):
    data, market, source = read_market(root, season)
    _, previous, prior = read_market(root, season - 1)
    rules = fantasy_scoring_for_season(season)['team']
    schedule = {int(e['roundNumber']): e for e in data['races']}
    history = [r for n in sorted(previous) for r in active(previous[n])]
    used, states, rows = set(), {}, []
    for rnd in range(1, len(schedule) + 1):
        quote = active(market[rnd])
        if rnd < 4:
            history.extend(quote)
            continue
        codes = {r['code'] for r in quote}
        reset = not states or any(not set(s['assets']) <= codes for s in states.values())
        if reset:
            recent = [r for r in history if r['season'] == season and r['round'] >= rnd - 3]
            team = starting_team(quote, recent, rules)
            states = {k: dict(assets=team['current'], bank=team['bank'], next_free=rules['free_transfers'])
                      for k, *_ in POLICIES}
        calendar = [schedule[n] for n in range(rnd, rnd + 5) if n in schedule]
        flat = forecast(quote, history, calendar, momentum=False)
        model = deepcopy(flat)
        for offset, week in enumerate(model):
            prices = projected_prices(quote, history, offset)
            for item in week['drivers'] + week['constructors']:
                item['price'] = prices[item['code']]
        for name, length, pricing, chips in POLICIES:
            before = states[name]
            weeks = model if pricing == 'model' else flat
            plan = plan_rolling(weeks[:length], before['assets'], before['bank'], before['next_free'],
                                rules=rules, triple_available=chips and name not in used,
                                rounds_left=len(schedule)-rnd+1)
            step = states[name] = plan['steps'][0]
            if step['triple']:
                used.add(name)
            net = score(step, {r['code']: r['actual_points'] for r in quote})
            rows.append(dict(year=season, policy=name, reset=reset, bank_before=before['bank'],
                             held=before['assets'], moves=len(step['transfers_in']), net=net,
                             conditional=plan['steps'][1:], **step))
        history.extend(quote)
        print(season, rnd, flush=True)
    return rows, [source, prior]


def run(output):
    paths = [Path(__file__), Path('src/fantasy_rolling.py'), Path('src/fantasy_prices.py'),
             Path('scripts/fantasy_horizon_replay.py'), Path('src/fantasy_team.py'), Path('src/fantasy_season_policy.py')]
    hashes = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    rows, sources = [], {}
    for season in (2024, 2025, 2026):
        records, sources[season] = replay(Path.cwd(), season)
        rows.extend(records)
    frame = pd.DataFrame(rows)
    summary = frame.groupby(['year', 'policy']).agg(rounds=('round','size'), resets=('reset','sum'),
        total=('net','sum'), moves=('moves','sum'), penalties=('transfer_penalty','sum'), triples=('triple','count'))
    output.mkdir(parents=True, exist_ok=False)
    summary.to_csv(output/'summary.csv')
    (output/'replay.json').write_text(json.dumps(dict(activated=False, sources=sources, hashes=hashes,
                                                     decisions=rows), indent=2, allow_nan=False))
    print(summary.groupby('policy').sum().to_string())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    run(parser.parse_args().output)
