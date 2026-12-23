from copy import deepcopy

import pytest

from scripts import p11_fantasy as p


def test_equal_risk_is_identity_and_excess_never_rewards():
    prior = [{"A": {"race_points": 10}, "B": {"race_points": 10}}]
    pace = {"A": 0., "B": 0.}
    for policy in p.POLICIES:
        assert p.shifts(policy, dict(A=.2, B=.2), pace, prior, -20.) == pace
    risk = dict(A=.1, B=.3)
    values = p.shifts("risk", risk, pace, prior, -20.)
    assert values == pytest.approx(dict(A=3.75, B=-3.75))
    assert p.shifts("excess", risk, pace, prior, -20.) == pytest.approx(dict(A=0, B=-3.75))
    assert p.shifts("placebo", risk, pace, prior, -20.) == pytest.approx(dict(A=-3.75, B=3.75))


def test_overlay_uses_only_last_five_race_scores():
    history = [{"A": dict(race_points=-20)}] + [{"A": dict(race_points=10, actual_points=999)}] * 5
    result = p.shifts("combined", dict(A=.3, B=.1), dict(A=2, B=0), history, -20)
    assert result == pytest.approx(dict(A=-1.75, B=2.5))
    with pytest.raises(ValueError):
        p.shifts("risk", dict(A=1), {}, history, -20)


def test_adjust_does_not_mutate_reference(monkeypatch):
    week = dict(drivers=[dict(code="A", points=5)], constructors=[dict(code="Z", points=4)])
    original = deepcopy(week)
    monkeypatch.setattr(p, "features", lambda: ({(2026, 1): {"A": .12}}, {(2026, 1): {"A": 2}}))
    adjusted = p.adjust("practice", 2026, 1, week, [])
    assert week == original
    assert adjusted["drivers"][0]["points"] == 7
    assert adjusted["constructors"] == original["constructors"]
