"""Replan synthetic teams through each season. Do not use for live activation."""
import argparse
import json
from pathlib import Path
from statistics import mean

import pandas as pd

from scripts.sprint_fantasy_backtest import read_market, starting_team
from src.fantasy_horizon import plan_horizon
from src.model_config import fantasy_scoring_for_season


def active(rows):
    return [r for r in rows if r['asset_type'] == 'constructor' or r['is_active'] == 'true']


def forecast(quote, history, calendar, momentum=True):
    """Read today's prices, prior results and scheduled names/formats only."""
    year, rnd = quote[0]['season'], quote[0]['round']
    if any((r['season'], r['round']) >= (year, rnd) for r in history):
        raise ValueError('History crossed decision cutoff.')
    if any((r['season'], r['round']) != (year, rnd) for r in quote):
        raise ValueError('Mixed quote rounds.')
    weeks = []
    for offset, event in enumerate(calendar):
        week = dict(event=event['name'], round=rnd + offset, drivers=[], constructors=[])
        for asset in quote:
            old = [r for r in history if r['asset_id'] == asset['asset_id']
                   and r['asset_type'] == asset['asset_type'] and r['actual_points'] is not None]
            recent = [r for r in old if r['season'] == year and r['round'] >= rnd - 3]
            circuit = [r for r in old if r['season'] == year - 1 and r['event'] == event['name']]
            # Shrink circuit dependence and recent form toward the market.
            def standard(row):
                return row['actual_points'] - (row['sprint_points'] or 0)

            price = asset['price']
            points = mean([price, *map(standard, recent), *map(standard, circuit)])
            if event['sprint']:
                sprints = [r['sprint_points'] for r in old if r['sprint_points'] is not None]
                points += mean([price / 4, *sprints[-3:]])
            if offset and momentum and recent:
                drift = (price - recent[0]['price']) / (rnd - recent[0]['round'])
                price = round(price + max(-0.3, min(0.3, drift / 2)), 1)
            week[asset['asset_type'] + 's'].append(dict(code=asset['code'], price=price, points=points))
        weeks.append(week)
    return weeks


def replay(root, season):
    data, market, source = read_market(root, season)
    _, previous, prior_source = read_market(root, season - 1)
    rules = fantasy_scoring_for_season(season)['team']
    schedule = {int(e['roundNumber']): e for e in data['races']}
    history = [r for n in sorted(previous) for r in active(previous[n])]
    states, rows = {}, []
    for rnd in range(1, len(schedule) + 1):
        quote = active(market[rnd])
        if rnd >= 4:
            codes = {r['code'] for r in quote}
            reset = not states or any(not set(s['assets']) <= codes for s in states.values())
            if reset:
                recent = [r for r in history if r['season'] == season and r['round'] >= rnd - 3]
                team = starting_team(quote, recent, rules)
                states = {name: dict(assets=team['current'], bank=team['bank'], next_free=rules['free_transfers'])
                          for name in ('one_week', 'flat_price', 'two_week')}
            calendar = [schedule[n] for n in (rnd, rnd + 1) if n in schedule]
            weeks = forecast(quote, history, calendar)
            flat = forecast(quote, history, calendar, momentum=False)
            for name, inputs in [('one_week', weeks[:1]), ('flat_price', flat), ('two_week', weeks)]:
                before = states[name]
                plan = plan_horizon(inputs, before['assets'], before['bank'], before['next_free'], rules=rules)
                step = states[name] = plan['steps'][0]
                actual = {r['code']: r['actual_points'] for r in quote}
                score = sum(actual[c] for c in step['assets']) + step['transfer_penalty']
                score += (rules['boost_multiplier'] - 1) * actual[step['boost']]
                rows.append(dict(year=season, policy=name, reset=reset, bank_before=before['bank'],
                                 held=before['assets'], net=score, moves=len(step['transfers_in']),
                                 conditional_next=plan['steps'][1:], **step))
        history.extend(quote)
    return rows, [source, prior_source]


def run(output):
    rows, sources = [], {}
    for season in (2024, 2025, 2026):
        records, sources[season] = replay(Path.cwd(), season)
        rows.extend(records)
    frame = pd.DataFrame(rows)
    summary = frame.groupby(['year', 'policy']).agg(
        rounds=('round', 'count'), resets=('reset', 'sum'), total=('net', 'sum'),
        moves=('moves', 'sum'), penalties=('transfer_penalty', 'sum'), bank=('bank', 'last'))
    output.mkdir(parents=True, exist_ok=False)
    summary.to_csv(output / 'summary.csv')
    (output / 'replay.json').write_text(json.dumps(dict(activated=False, sources=sources, decisions=rows),
                                                   indent=2, allow_nan=False))
    print(summary.to_string())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    run(parser.parse_args().output)
