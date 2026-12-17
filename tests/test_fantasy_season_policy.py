from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest

from scripts.fantasy_season_policy import realised
from scripts.fantasy_season_replay import replay
from src.fantasy_season_policy import State, advance, decide, final_fix, resolve_final_fix


def asset(code, points, price=10):
    return {'code': code, 'points': points, 'price': price}


def market():
    return ([asset(f'D{i}', 20 - i) for i in range(6)], [asset('T1', 22), asset('T2', 20)])


def held():
    return State(tuple([f'D{i}' for i in range(5)] + ['T1', 'T2']), 30, 0, frozenset(), 1)


def test_triple_uses_distinct_regular_boost_and_is_consumed_once():
    ds, cs = market()
    decision = decide(ds, cs, State(), rounds_left=1)
    assert (decision['chip'], decision['triple'], decision['boost']) == ('triple_boost', 'D0', 'D1')
    assert decide(ds, cs, advance(State(), decision), rounds_left=1)['chip'] != 'triple_boost'


def test_limitless_restores_original_team_and_resets_carry():
    _, cs = market()
    ds = [asset(f'D{i}', 15 - i, 10) for i in range(5)] + [asset(f'X{i}', 45 - i, 30) for i in range(5)]
    state = held()
    decision = decide(ds, cs, state, rounds_left=1)
    assert decision['chip'] == 'limitless'
    assert decision['cost'] > decision['budget']
    result = advance(state, decision)
    assert (result.assets, result.bank, result.carry) == (state.assets, state.bank, 0)


def test_wildcard_waives_transfer_penalties():
    ds, cs = market()
    ds += [asset(f'X{i}', 40) for i in range(5)]
    state = State(held().assets, 30, 0, frozenset({'triple_boost', 'limitless'}), 4)
    decision = decide(ds, cs, state, rounds_left=1)
    assert decision['chip'] == 'wildcard' and decision['penalty'] == 0
    assert decision['transfers'] == 5


def test_autopilot_is_value_of_best_driver_in_each_draw():
    ds, cs = market()
    ds = [{**a, 'points': 10} for a in ds]
    draws = {a['code']: [10.0, 10.0] for a in ds}
    draws['D0'], draws['D1'] = [20, 0], [0, 20]
    state = State(held().assets, 30, 0, frozenset({'triple_boost', 'limitless'}), 4)
    decision = decide(ds, cs, state, rounds_left=1, draws=draws)
    assert decision['chip'] == 'autopilot'
    assert decision['gain'] == pytest.approx(10)


def test_no_negative_requires_components_and_scores_from_clipped_asset_totals():
    ds, cs = market()
    state = State(held().assets, 30, 0, frozenset({'triple_boost', 'limitless'}), 4)
    assert decide(ds, cs, state, rounds_left=1)['unavailable']['no_negative']
    clipped = {a['code']: a['points'] + 25 for a in ds + cs}
    decision = decide(ds, cs, state, rounds_left=1, clipped=clipped)
    assert decision['chip'] == 'no_negative'
    assert realised(decision, {}, {}) is None
    assert realised(decision, {}, clipped) == decision['expected_net']


def test_final_fix_moves_boost_only_for_remaining_scoring_and_restores():
    ds, cs = market()
    state = held()
    locked = decide(ds, cs, state, rounds_left=3, allow_chips=False)
    after_q = {a['code']: 20 for a in ds}
    after_q['D0'], after_q['D5'] = -10, 25
    fix = final_fix(state, locked, {a['code']: a['price'] for a in ds}, after_q, rounds_left=3)
    assert (fix['outgoing'], fix['incoming'], fix['boost']) == ('D0', 'D5', 'D5')
    result = resolve_final_fix(state, locked, fix)
    assert result.assets == state.assets and 'final_fix' in result.used
    assert final_fix(result, locked, {a['code']: a['price'] for a in ds}, after_q, rounds_left=1) is None


def test_sequence_is_stateful_and_rejects_late_or_unknown_rules():
    ds, cs = market()
    when = datetime(2026, 3, 1, tzinfo=timezone.utc)
    rows = [{'round': i + 1, 'forecast_at': (when + timedelta(days=i * 7)).isoformat(),
             'lock': (when + timedelta(days=i * 7, hours=2)).isoformat(),
             'results_at': (when + timedelta(days=i * 7 + 1)).isoformat(),
             'drivers': ds, 'constructors': cs, 'actual': {a['code']: a['points'] for a in ds + cs}}
            for i in range(4)]
    packet = {'rules_version': '2026', 'total_rounds': 4, 'rounds': rows}
    report = replay(packet)
    assert report['records'][-1]['policies']['autonomous']['state']['played'] == 4
    assert report['totals']['autonomous'] > report['totals']['no_chips']
    bad = deepcopy(packet)
    bad['rounds'][1]['forecast_at'] = bad['rounds'][1]['results_at']
    with pytest.raises(ValueError, match='ordered'):
        replay(bad)
    with pytest.raises(ValueError, match='Rules'):
        replay({**packet, 'rules_version': '2027'})
