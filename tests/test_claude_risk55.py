import pytest
from math import isclose, sqrt

from scripts import claude_risk55 as risk


def rnd(**pts):
    return {c: {'actual_points': p} for c, p in pts.items()}


TEAM = {'drivers': ['D1', 'D2'], 'constructors': ['C1'], 'boost': 'D1'}
PRIOR = [rnd(D1=x, D2=0, C1=0) for x in (1, 2, 3, 4)]
OWNER = {'D1': 'X', 'D2': 'X', 'C1': 'X'}


def test_semideviation_downside_only_and_depth():
    prior = [rnd(A=x) for x in (1, 2, 3, 6)] + [rnd(B=1)]
    assert isclose(risk.semideviation(prior, 'A'), sqrt(1.25))
    assert risk.semideviation(prior[:2], 'A') == 0.
    assert risk.semideviation([rnd(A=-100)] + [rnd(A=5)] * 12, 'A') == 0.


def test_tail_counts_boosted_driver_twice():
    # sums 2x: 2,4,6,8 -> mean 5, worst quarter [2] -> 3
    assert isclose(risk.tail(TEAM, PRIOR), 3.)
    eight = [rnd(D1=x, D2=0, C1=0) for x in range(1, 9)]
    assert isclose(risk.tail(TEAM, eight), 9. - 3.)


def test_tail_requires_four_complete_rounds():
    assert risk.tail(TEAM, PRIOR[:3]) == 0.
    assert risk.tail(TEAM, PRIOR[:3] + [rnd(D1=9, D2=1)]) == 0.
    assert risk.tail(TEAM, [rnd(D1=50)] + PRIOR) == risk.tail(TEAM, PRIOR)


def test_crowding_extra_teammates():
    assert risk.crowding(TEAM, OWNER) == 2
    assert risk.crowding(TEAM, {'D1': 'X', 'C1': 'X'}) == 1
    assert risk.crowding(TEAM, {}) == 0


def test_objective_net_boost_penalty_and_risk():
    scores = {'D1': 10., 'D2': 5., 'C1': 3.}
    team = dict(TEAM, penalty=-10.)
    assert risk.objective(team, scores, PRIOR, OWNER, 0, 0) == 18.
    assert risk.objective(team, scores, PRIOR, OWNER, 0.25, 0) == 17.25
    assert risk.objective(team, scores, PRIOR, OWNER, 0, 2.) == 14.
    assert risk.objective(team, scores, PRIOR, OWNER, 0.25, 2.) == 13.25
    assert risk.objective(TEAM, scores, PRIOR, OWNER, 0, 0) == 28.


def test_params_and_unknown_policy():
    assert risk.POLICIES == ('cc_tail', 'cc_team', 'cc_blend')
    assert risk.PARAMS['cc_blend'][:2] == (0.15, 1.)
    with pytest.raises(ValueError, match='Unknown policy'):
        risk.choose('nope', {}, None, [], [], {}, 1, None, None, None, None)
