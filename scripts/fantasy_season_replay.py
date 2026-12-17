"""Walk a complete sequence of pre-lock packets with separate baseline and chip state."""
from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from scripts.fantasy_season_policy import realised
from scripts.prelock_fantasy_backtest import read, timestamp
from src.fantasy_season_policy import State, decide, final_fix, resolve_final_fix


def replay(packet):
    if packet['rules_version'] != '2026':
        raise ValueError('Rules must be verified before a different season can use the engine.')
    total = packet['total_rounds']
    rounds = packet['rounds']
    if not isinstance(total, int) or not 0 < len(rounds) <= total:
        raise ValueError('Invalid season length.')
    states = {'no_chips': State(), 'autonomous': State()}
    records = []
    last_lock = None
    previous_results_time = None
    for number, row in enumerate(rounds, 1):
        lock = timestamp(row['lock'])
        asof = timestamp(row['forecast_at'])
        scored_at = timestamp(row['results_at'])
        if (row['round'] != number or not asof < lock < scored_at
                or (last_lock is not None and lock <= last_lock)
                or (previous_results_time is not None and asof <= previous_results_time)):
            raise ValueError('Replay needs ordered, consecutive rounds with pre-lock forecasts and settled earlier rounds.')
        last_lock, previous_results_time = lock, scored_at
        results = {}
        ds, cs = row['drivers'], row['constructors']
        for policy, state in states.items():
            enabled = policy == 'autonomous'
            remaining = total - number + 1
            decision = decide(ds, cs, state, rounds_left=remaining,
                              draws=row.get('draws'), clipped=row.get('clipped'),
                              allow_chips=enabled)
            fix = None
            post = row.get('post_qualifying')
            if enabled and post:
                observed, q_end, next_start = (timestamp(post[k]) for k in
                                               ('forecast_at', 'qualifying_end', 'next_scoring_start'))
                if not lock < q_end <= observed < next_start < scored_at:
                    raise ValueError('Invalid Final Fix decision window.')
                driver_codes = {a['code'] for a in ds}
                if not set(post['expected_remaining']) <= driver_codes:
                    raise ValueError('Final Fix can substitute drivers only.')
                prices = {a['code']: a['price'] for a in ds}
                fix = final_fix(state, decision, prices, post['expected_remaining'], rounds_left=remaining)
            points = realised(decision, row['actual'], row.get('actual_no_negative', {}))
            if fix:
                actual_remaining = post['actual_remaining']
                factor = 2 if decision['boost'] == fix['outgoing'] else 1
                points += factor * (actual_remaining[fix['incoming']] - actual_remaining[fix['outgoing']])
            after = resolve_final_fix(state, decision, fix)
            states[policy] = after
            report_state = {**asdict(after), 'used': sorted(after.used)}
            results[policy] = {'decision': decision, 'final_fix': fix, 'points': points, 'state': report_state}
        records.append({'round': number, 'lock': row['lock'], 'policies': results})
    totals = {}
    for p in states:
        observed = [r['policies'][p]['points'] for r in records]
        totals[p] = sum(observed) if all(x is not None for x in observed) else None
    return {'rules_version': '2026', 'mode': 'offline_replay', 'records': records, 'totals': totals}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('packet', type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    result = replay(read(args.packet))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
    print(json.dumps({'rounds': len(result['records']), 'totals': result['totals']}))
