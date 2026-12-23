"""Make a review-only Abu Dhabi Fantasy card from local, pre-lock snapshots."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

import pandas as pd

from scripts.prelock_fantasy_backtest import active, capture, capture_index, read, timestamp
from src.app_services.automation_feed import forecast_feed
from src.app_services.beta import digest, verified_snapshot
from src.fantasy_market import archive_root
from src.fantasy_season_policy import CHIPS, State, decide
from src.fantasy_team import market_assets, pick_teams

YEAR, ROUND, EVENT = 2026, 23, 'Abu Dhabi Grand Prix'
LOCK = datetime(2026, 12, 5, 14, tzinfo=timezone.utc)
# Use the existing snapshot only. This tool never requests new game data.
QUOTE = datetime.fromisoformat('2026-12-03T23:02:39.894206+00:00')
STAGES = {'PRE': 0, 'FP1': 1, 'FP2': 2, 'FP3': 3}
LINK = 'https://fantasy.formula1.com/'


def eligible_forecasts(runs, now):
    if now >= LOCK:
        raise ValueError('Abu Dhabi team lock has passed; no current lineup recommendation.')
    choices = []
    for run in runs:
        c = run['context']
        stage = c['session']
        if ((c['year'], c.get('round'), c['event']) != (YEAR, ROUND, EVENT)
                or stage not in STAGES or run['category'] != 'prospective'):
            continue
        created = timestamp(run['created_at'])
        cutoff = timestamp(c['data_cutoff_utc'])
        if cutoff <= created <= now and created < LOCK:
            choices.append((STAGES[stage], created, run['id'], run))
    return [row[-1] for row in sorted(choices, key=lambda row: row[:3], reverse=True)]


def recommendations(drivers, teams, plan=None):
    if plan is None:
        best, = pick_teams(drivers, teams, budget=100., top=1)
        return {'mode': '100m_reference_draft', 'recommendation': best, 'chip': None,
                'warning': 'Reference draft only. Held team, available transfers and chips are unknown.'}

    current = plan['assets']
    if len(current) != 7 or len(set(current)) != 7:
        raise ValueError('A held team needs seven distinct assets.')
    bank = float(plan['bank'])
    free = plan['free_transfers']
    if not 0 <= bank <= 100 or type(free) is not int or not 0 <= free <= 3:
        raise ValueError('Need a valid bank and remaining free transfers.')
    inactive = plan.get('inactive_assets', {})
    if not set(inactive) <= set(current) or set(inactive) & {r['code'] for r in drivers + teams}:
        raise ValueError('Inactive hold is not consistent with the current market.')
    pool = drivers + [{'code': code, 'team': '', 'price': float(price), 'points': 0.0}
                      for code, price in inactive.items()]
    best, = pick_teams(pool, teams, current=current, bank=bank, free_transfers=free,
                       exclude=tuple(inactive), top=1)
    values = {row['code']: row['points'] for row in drivers + teams}
    held_drivers = [row['code'] for row in drivers if row['code'] in current]
    boost, keep = None, None
    if inactive:
        fallback, = pick_teams(pool, teams, current=current, bank=bank, free_transfers=free,
                               include=[c for c in current if c not in inactive],
                               exclude=tuple(inactive), top=1)
        keep = fallback['expected_points']
        boost = fallback['boost']
        fallback_in = fallback['transfers_in']
    else:
        boost = max(sorted(held_drivers), key=values.get)
        keep = sum(values[c] for c in current) + values[boost]
        fallback_in = []
    chip = None
    warning = 'Chip availability not supplied; no chip recommendation.'
    if 'available_chips' in plan:
        available = set(plan['available_chips'])
        if available - set(CHIPS):
            raise ValueError('Unknown available Fantasy chip.')
        if available == {'final_fix'}:
            warning = 'Final Fix is your only chip. It is a separate post-qualifying choice.'
        elif free >= 2 and not inactive:
            state = State(tuple(current), bank, free - 2, frozenset(set(CHIPS) - available), 22)
            pick = decide(drivers, teams, state, rounds_left=1)
            if pick['chip']:
                chip = pick
            warning = ('Autopilot and No Negative require per-simulation scores, which this card does not have. '
                       'Final Fix is a separate post-qualifying choice.')
        else:
            warning = 'Chip analysis is incomplete with an inactive held driver or a partial transfer allowance.'
    return {'mode': 'held_team', 'recommendation': best, 'hold_boost': boost, 'inactive_assets': sorted(inactive),
            'fallback_in': fallback_in, 'keep_expected': round(keep, 2),
            'gain_over_keep': round(best['expected_points'] - keep, 2), 'chip': chip, 'warning': warning}


def build(root, now, plan=None):
    runs = []
    for run in forecast_feed(root, str(root))['runs']:
        if run['context']['event'] != EVENT or run['context']['year'] != YEAR:
            continue
        try:
            manifest = read(Path(run['id']) / 'frozen' / 'manifest.json')
            runs.append({**run, 'context': manifest['context']})
        except (OSError, KeyError, ValueError):
            continue
    cards = eligible_forecasts(runs, now)
    if not cards:
        raise ValueError('No published pre-lock Abu Dhabi forecast is available.')
    archive = archive_root(root)
    candidates = (entry for entry in capture_index(archive, YEAR).get(ROUND, []) if entry[0] == QUOTE)
    quotes, quote_meta = capture(archive, candidates, status='unavailable', year=YEAR, round_number=ROUND, event=EVENT)
    if plan:
        for code, price in plan.get('inactive_assets', {}).items():
            if not any(r['code'] == code and r['asset_type'] == 'driver' and not active(r)
                       and float(r['price']) == float(price) for r in quotes):
                raise ValueError('An inactive held driver is not verified by the saved price snapshot.')
    quotes = [r for r in quotes if active(r)]
    if not quotes or len({r['code'] for r in quotes}) != len(quotes):
        raise ValueError('The existing price snapshot is missing or ambiguous.')
    failures = []
    for source in cards:
        folder = Path(source['id'])
        try:
            manifest = verified_snapshot(folder)
            if manifest['context'] != source['context']:
                raise ValueError('Forecast manifest context changed.')
            constructor_path = Path(source['output_dir']) / 'fantasy_constructor_summary.csv'
            driver_path = folder / 'frozen' / 'simulation_summary.csv'
            drivers, teams, missing = market_assets(quotes, pd.read_csv(driver_path), pd.read_csv(constructor_path))
            if (missing or len(drivers + teams) != len(quotes)
                    or {a['code'] for a in drivers + teams} != {r['code'] for r in quotes}):
                raise ValueError('Forecast and saved market disagree on the eligible field.')
        except (OSError, KeyError, ValueError) as exc:
            failures.append(f"{source['context']['session']}: {exc}")
            continue
        result = recommendations(drivers, teams, plan)
        return {**result, 'event': EVENT, 'stage': source['context']['session'],
                'forecast_at': source['created_at'], 'lock': LOCK.isoformat(), 'quote': quote_meta,
                'job': folder.name, 'manifest_sha256': digest(folder/'frozen'/'manifest.json'),
                'constructor_source_sha256': digest(constructor_path), 'unavailable_forecasts': failures}
    raise ValueError('No complete forecast and market pair: ' + '; '.join(failures))


def render(card):
    best = card['recommendation']
    lines = ['# Abu Dhabi Fantasy review card', '',
             f"Team lock: 14:00 UK time, Saturday 5 December 2026. Forecast: {card['stage']}.",
             f"Price snapshot: {card['quote']['captured_at']}. Compare prices in the app before applying.", '',
             'Drivers: ' + ', '.join(a['code'] for a in best['drivers']),
             'Constructors: ' + ', '.join(a['code'] for a in best['constructors']),
             f"2x: {best['boost']}. Cost: {best['cost']:.1f}m. Projected points: {best['expected_points']:.1f}."]
    if card['mode'] == 'held_team':
        comparison = ('Keep and boost ' + card['hold_boost'] if not card['inactive_assets'] else
                      'Replace only inactive ' + ', '.join(card['inactive_assets']) + ' with '
                      + ', '.join(card['fallback_in']))
        lines += [f"{comparison}: {card['keep_expected']:.1f} projected points. "
                  f"Suggested changes: {card['gain_over_keep']:+.1f} vs this baseline, including penalties.",
                  'Out: ' + (', '.join(best['transfers_out']) or 'none'),
                  'In: ' + (', '.join(best['transfers_in']) or 'none')]
    if card['chip']:
        chip = card['chip']
        lines += [f"Chip option: {chip['chip']}, {chip['gain']:+.1f} projected vs best no-chip lineup.",
                  'Chip drivers: ' + ', '.join(chip['drivers']), 'Chip constructors: ' + ', '.join(chip['constructors']),
                  f"Chip 2x: {chip['boost']}" + (f"; 3x: {chip['triple']}." if chip['triple'] else '.')]
    lines += ['', card['warning'], '', f'For manual review and entry only: {LINK}']
    return '\n'.join(lines) + '\n'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, help='Optional offline JSON with assets, bank, free_transfers and available_chips.')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    try:
        card = build(Path.cwd(), now, read(args.plan) if args.plan else None)
    except (OSError, KeyError, ValueError, TypeError) as exc:
        parser.exit(1, f'No review card: {exc}\n')
    report = render(card)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open('x', encoding='utf-8') as stream:
            stream.write(report)
    print(report)
