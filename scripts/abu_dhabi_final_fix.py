"""Compare backupteam12's confirmed locked drivers for a manual Final Fix."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from math import isfinite
from pathlib import Path

import pandas as pd

from scripts.abu_dhabi_fantasy_card import EVENT, LOCK, QUOTE, ROUND, YEAR
from scripts.prelock_fantasy_backtest import active, capture, capture_index, read, timestamp
from src.app_services.automation_feed import forecast_feed
from src.app_services.beta import verified_snapshot
from src.app_services.grid_updates import forecast_grid_status
from src.fantasy_market import archive_root
from src.fantasy_season_policy import CHIPS, State, final_fix

QUALI_END = datetime(2026, 12, 5, 15, tzinfo=timezone.utc)
RACE = datetime(2026, 12, 6, 13, tzinfo=timezone.utc)


def decision(plan, prices, remaining):
    if plan.get('team') != 'backupteam12' or plan.get('available_chips') != ['final_fix']:
        raise ValueError('This check is only for backupteam12 with Final Fix available.')
    drivers, boost, bank = tuple(plan['drivers']), plan['boost'], float(plan['bank'])
    if (len(drivers) != 5 or len(set(drivers)) != 5 or boost not in drivers or not isfinite(bank) or bank < 0
            or not set(drivers) <= prices.keys() or not set(drivers) <= remaining.keys()):
        raise ValueError('Need the exact five locked drivers, 2x pick and remaining bank.')
    spent = sum(prices[c] for c in drivers)
    locked = {'chip': None, 'drivers': drivers, 'boost': boost, 'budget': spent + bank, 'cost': spent}
    state = State(drivers, bank, 0, frozenset(set(CHIPS) - {'final_fix'}), 22)
    proposal = final_fix(state, locked, prices, remaining, rounds_left=1)
    return proposal if proposal and proposal['expected_gain_remaining'] >= 3 else None


def race_only_points(summary):
    """Exclude every banked session from a weekend-total forecast."""
    race = summary['avg_fantasy_points'] - summary['avg_quali_points']
    if 'avg_sprint_fantasy_points' in summary:
        race = race - summary['avg_sprint_fantasy_points']
    return race.to_dict()


def build(root, now, plan):
    if not QUALI_END <= timestamp(plan['confirmed_at']) <= now < RACE:
        raise ValueError('Need post-qualifying lineup confirmation before the race starts.')
    archive = archive_root(root)
    prices, _ = capture(archive, (e for e in capture_index(archive, YEAR).get(ROUND, []) if e[0] == QUOTE),
                        status='unavailable', year=YEAR, round_number=ROUND, event=EVENT)
    active_drivers = [r for r in prices if active(r) and r['asset_type'] == 'driver']
    price_map = {r['code']: float(r['price']) for r in active_drivers}
    if len(price_map) != len(active_drivers) or any(not isfinite(v) or v <= 0 for v in price_map.values()):
        raise ValueError('The pinned price snapshot does not uniquely price every active driver.')
    for run in forecast_feed(root, str(root))['runs']:
        if run['context'] != {'year': YEAR, 'event': EVENT, 'session': 'Q'}:
            continue
        folder = Path(run['id'])
        manifest = verified_snapshot(folder)
        context = manifest['context']
        captured = timestamp(manifest['created_at_utc'])
        if (context.get('round') != ROUND or manifest['category'] != 'prospective'
                or not LOCK <= timestamp(context['data_cutoff_utc']) <= captured <= now
                or captured < QUALI_END):
            continue
        summary = pd.read_csv(folder / 'frozen' / 'simulation_summary.csv').set_index('Driver', verify_integrity=True)
        grid_status = forecast_grid_status(
            root, folder, {**context, 'race_start_utc': RACE.isoformat()}, cutoff=now)
        if grid_status['status'] in {'grid_update_available', 'no_saved_grid'}:
            raise ValueError('The saved Q forecast has no usable current starting grid.')
        remaining = race_only_points(summary)
        if not set(price_map) <= remaining.keys() or any(not isfinite(remaining[c]) for c in price_map):
            raise ValueError('The Q forecast does not cover the priced starting field.')
        proposal = decision(plan, price_map, {c: remaining[c] for c in price_map})
        return {'forecast': folder.name, 'race_start': RACE.isoformat(), 'review_only': True,
                'minimum_expected_gain': 3, 'points_basis': 'race_only',
                'grid_status': grid_status['status'], 'proposal': proposal}
    raise ValueError('No verified post-qualifying Abu Dhabi forecast is available.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--locked-plan', type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(build(Path.cwd(), datetime.now(timezone.utc), read(args.locked_plan)),
                         indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f'No Final Fix card: {exc}\n')
