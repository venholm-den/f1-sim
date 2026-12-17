from copy import deepcopy

import pytest

from scripts.fantasy_horizon_replay import forecast
from src.fantasy_horizon import plan_horizon


def week(rnd, scores, prices):
    drivers = [dict(code=c, points=p, price=v) for c, p, v in zip('ABC', scores, prices)]
    return dict(event=str(rnd), round=rnd, drivers=drivers, constructors=[dict(code='X', points=2, price=4)])


RULES = dict(drivers=1, constructors=1, free_transfers=1, transfer_penalty=-10, boost_multiplier=2)


def test_cash_and_revaluation_change_purchase():
    now = week(1, [3, 4, 0], [5, 5, 7])
    later = week(2, [1, 1, 20], [7, 5, 7])
    args = ['A', 'X'], 0, 1
    assert plan_horizon([now], *args, rules=RULES)['steps'][0]['boost'] == 'B'
    plan = plan_horizon([now, later], *args, rules=RULES)
    a, b = plan['steps']
    assert a['boost'] == 'A' and b['boost'] == 'C'
    assert a['next_free'] == b['free_transfers'] == 2
    assert b['bank'] == 0 and plan['expected_points'] == 50
    assert plan_horizon([now, later], args[0], 2, 1, rules=RULES)['steps'][0]['boost'] == 'B'


def test_penalty_and_rollover():
    now = week(1, [0, 20, 0], [5, 5, 7])
    step = plan_horizon([now], ['A', 'X'], 1, 0, rules=RULES)['steps'][0]
    assert step['transfer_penalty'] == -10 and step['expected_points'] == 32
    assert step['next_free'] == 1
    assert plan_horizon([now], ['B', 'X'], 1, 2, rules=RULES)['steps'][0]['next_free'] == 2


def test_reject_changed_or_duplicate_roster():
    now = week(1, [0, 20, 0], [5, 5, 7])
    later = deepcopy(now)
    later['round'] = 2
    for code in ('B', 'D'):
        later['drivers'][0]['code'] = code
        with pytest.raises(ValueError):
            plan_horizon([now, later], ['A', 'X'], 0, 1, rules=RULES)


def test_no_current_outcome_leak_and_circuit_adjustment():
    asset = dict(code='A', asset_id='A', asset_type='driver', season=2026, round=4,
                 price=8, event='Monaco', actual_points=-100, price_change=5)
    history = [dict(asset, season=2025, actual_points=14, sprint_points=None),
               dict(asset, round=3, actual_points=8, price=7, sprint_points=None)]
    calendar = [dict(name=n, sprint=False) for n in ('Monaco', 'Monza')]
    result = forecast([asset], history, calendar)
    asset.update(actual_points=100, price_change=-4)
    assert forecast([asset], history, calendar) == result
    assert result[0]['drivers'][0]['points'] == 10
    assert result[1]['drivers'][0] == dict(code='A', price=8.3, points=8)
    with pytest.raises(ValueError, match='cutoff'):
        forecast([asset], history + [asset], calendar)
