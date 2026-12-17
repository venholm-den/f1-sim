from datetime import timedelta

import pytest

from scripts.abu_dhabi_fantasy_card import EVENT, LOCK, eligible_forecasts, recommendations


def run(stage, at):
    stamp = at.isoformat()
    return {'id': stage, 'created_at': stamp, 'category': 'prospective',
            'context': {'year': 2026, 'round': 23, 'event': EVENT, 'session': stage, 'data_cutoff_utc': stamp}}


def test_select_latest_pre_quali_stage_without_late_forecasts():
    now = LOCK - timedelta(minutes=20)
    runs = [run('FP2', now-timedelta(hours=2)), run('FP3', now), run('FP3', LOCK), run('Q', now)]
    assert [r['context']['session'] for r in eligible_forecasts(runs, now)] == ['FP3', 'FP2']
    with pytest.raises(ValueError, match='lock'):
        eligible_forecasts(runs, LOCK)


def test_inactive_hold_is_sellable_but_not_selectable():
    drivers = [{'code': f'D{i}', 'price': 5, 'points': 10 + i} for i in range(6)]
    teams = [{'code': k, 'price': 10, 'points': 25} for k in ('T1', 'T2')]
    plan = {'assets': ['D0', 'D1', 'D2', 'D3', 'OUT', 'T1', 'T2'], 'bank': 0,
            'free_transfers': 3, 'inactive_assets': {'OUT': 5}}
    result = recommendations(drivers, teams, plan)
    assert result['inactive_assets'] == ['OUT']
    assert result['fallback_in'] == ['D5']
    assert 'OUT' in result['recommendation']['transfers_out']
    assert 'OUT' not in {a['code'] for a in result['recommendation']['drivers']}
    assert result['recommendation']['transfer_penalty'] == 0
    assert result['chip'] is None
