from copy import deepcopy

import pytest

from scripts.rolling_replay import score
from src.fantasy_rolling import plan_rolling


RULES = dict(drivers=2, constructors=1, free_transfers=1)


def week(rnd, scores=(2, 1, 0), prices=(4, 4, 5)):
    return dict(event=f'Race {rnd}', round=rnd,
                drivers=[dict(code=c, price=v, points=p) for c,p,v in zip('ABC', scores, prices)],
                constructors=[dict(code='X', price=10, points=5)])


def plan(weeks, **kwargs):
    return plan_rolling(weeks, ['A','B','X'], 0, 1, rules=RULES, **kwargs)


def test_triple_is_used_once_on_best_pair_and_not_reused():
    weeks = [week(1), week(2, (20, 12, 1)), week(3)]
    result = plan(weeks)
    assert [s['triple'] for s in result['steps']] == [None, 'A', None]
    move = result['steps'][1]
    assert move['boost'] == 'B'
    assert score(move, {'A':20, 'B':12, 'X':5}) == move['expected_points'] == 89
    assert all(not s['triple'] for s in plan(weeks, triple_available=False)['steps'])


def test_reserve_saves_chip_until_end_and_releases_at_final_race():
    assert not plan([week(1)], rounds_left=10)['steps'][0]['triple']
    assert plan([week(1)], rounds_left=1)['steps'][0]['triple'] == 'A'


def test_prices_allow_future_upgrade_with_capped_carry():
    weeks = [week(i) for i in range(1,5)] + [week(5, (10, 0, 20), (4, 5, 5))]
    saved = deepcopy(weeks)
    result = plan(weeks)
    assert weeks == saved
    assert [s['free_transfers'] for s in result['steps']] == [1,2,2,2,2]
    last = result['steps'][-1]
    assert last['transfers_in'] == ['C'] and last['bank'] == 0
    weeks[-1]['drivers'][1]['price'] = 4
    assert not plan(weeks)['steps'][-1]['transfers_in']


def test_no_gap_or_identity_leakage():
    for weeks in ([], [week(1),week(3)], [week(i) for i in range(6)]):
        with pytest.raises(ValueError):
            plan(weeks)
    later = week(2)
    later['drivers'][1]['code'] = 'Z'
    with pytest.raises(ValueError):
        plan([week(1), later])


def test_conserving_transfer_unlocks_double_swap_without_penalty():
    weeks = [week(1, (10, 9, 11), (4,4,4)), week(2, (10, 9, 1), (4,4,4))]
    for w in weeks:
        w['constructors'].append(dict(code='Y', price=10, points=25 if w['round']==2 else 0))
    # Immediate swap to C would need undoing when Y improves next week.
    assert plan(weeks[:1], triple_available=False)['steps'][0]['transfers_in'] == ['C']
    steps = plan(weeks, triple_available=False)['steps']
    assert steps[0]['transfers_in'] == []
    assert steps[1]['transfers_in'] == ['Y']
