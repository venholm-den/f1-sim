from copy import deepcopy

import pytest

from scripts import cc57_boost, cc57_calendar, cc57_form, cc57_move


@pytest.mark.parametrize('policy', cc57_calendar.PARAMS)
def test_calendar_preserves_inventory_and_fix(policy):
    gains = [{'final_fix': 12, 'limitless': 70}, {'limitless': 30, 'wildcard': -1}]
    saved = deepcopy(gains)
    adjusted = cc57_calendar.adjust(policy, gains, {}, 1, {})
    assert gains == saved
    assert adjusted[0]['final_fix'] == 12
    assert adjusted[1]['wildcard'] == -1
    assert [set(r) for r in adjusted] == [set(r) for r in gains]


@pytest.mark.parametrize('policy', cc57_boost.PARAMS)
def test_boost_ignores_current_result_and_unowned_driver(policy):
    week = dict(drivers=[dict(code=c, points=i) for i,c in enumerate('ABC')])
    quote = [dict(code=c, asset_type='driver', season=2026, round=1) for c in 'ABC']
    history = [{'A': dict(quote[0], race_points=10000, qualifying_points=100)}]
    assert cc57_boost.select(policy, {'drivers':['A','B']}, week, quote, history, False) == 'B'


@pytest.mark.parametrize('policy', cc57_form.PARAMS)
def test_no_form_shift_on_future_only_input(policy):
    drivers = [dict(code=c, price=5, points=10) for c in 'AB']
    week = dict(drivers=drivers, constructors=[])
    quote = [dict(a, asset_type='driver', season=2026, round=1) for a in drivers]
    history = [{a['code']:dict(a, race_points=i*10) for i,a in enumerate(quote)}]
    assert cc57_form.project(policy, week, quote, history, False) == week


def test_regret_rules_distinguish_peak_and_average():
    assert cc57_move._regret([10, 6], [10, 10], 'max') == 4
    assert cc57_move._regret([10, 6], [10, 10], 'mean') == 2
