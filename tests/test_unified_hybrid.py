import pytest

from scripts.unified_hybrid import hold, select


def week(a, b):
    return dict(event='Example', round=1, drivers=[dict(code='A', points=a), dict(code='B', points=b)],
                constructors=[])


def path(code, later=0, fee=0):
    return [dict(assets=[code], boost=code, transfer_penalty=fee), dict(expected_points=later)]


def test_hold_carries_free_transfer_and_preserves_boost():
    state = dict(current=['A','B'], free_transfers=2, bank=.4, rounds_left=1)
    step, = hold([week(3, 7)], state, 'A', dict(free_transfers=2))
    assert step['expected_points'] == 13 and step['bank'] == .4 and step['next_free'] == 3
    with pytest.raises(ValueError):
        hold([week(3,7)], state, 'C', dict(free_transfers=2))


def test_consensus_values_later_rounds_and_fees():
    models = dict(direct=[week(0,5), {}], form=[week(3,2), {}], equal=[week(1.5,3.5), {}])
    paths = dict(keep=path('A'), equal=path('B', 3), direct=path('B', 4, -10), form=path('A'))
    winner, gains = select(paths, models)
    assert winner == 'equal'
    assert gains['equal'] == {'direct':13, 'form':1}
    assert gains['direct']['form'] == -8
    assert select(paths, models, opening=True)[0] == 'keep'


def test_reject_short_path():
    with pytest.raises(ValueError, match='Mismatched'):
        select(dict(keep=path('A')), dict(equal=[week(1,2)]))
