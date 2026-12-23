import pytest

from scripts.opening57 import exclusion, summarize


def test_exclusion_preserves_projections_and_original():
    week = dict(drivers=[dict(code='A', points=1)], constructors=[dict(code='B'), dict(code='C')])
    lineup = dict(drivers=['A'], constructors=['B'])
    result, excluded = exclusion(week, lineup, 1)
    assert excluded == 'B'
    assert result == dict(drivers=week['drivers'], constructors=[dict(code='C')])
    assert len(week['constructors']) == 2
    with pytest.raises(ValueError, match='Unmatched'):
        exclusion(result, lineup, 1)


def test_opening_and_carried_effects():
    team = dict(drivers=['X'], constructors=['Y'], boost='X', expected_net=30)
    row = dict(year=2026, chip=None, lineup=team, net=35)
    path = [dict(row, excluded='Z'), dict(net=20)]
    control = [dict(row, lineup=dict(team, drivers=['Z'], boost='Z', expected_net=32), net=30), dict(net=40)]
    result = summarize(path, control)
    assert result['projected_delta'] == -2
    assert result['opening_delta'] == 5
    assert result['later_delta'] == -20
    assert result['delta'] == -15
    with pytest.raises(ValueError, match='Invalid exclusion'):
        summarize([dict(path[0], chip='wildcard')], control)
