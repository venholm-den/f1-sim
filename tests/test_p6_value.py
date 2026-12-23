import pytest

from scripts.p6_value import adjust


def fixture():
    week = dict(round=2, drivers=[dict(code="A", points=20, price=10)],
                constructors=[dict(code="X", points=12, price=10)])
    prior = [dict(A=dict(season=2026, round=1, asset_type="driver", price=10,
                         actual_points=20, price_change=.6, sprint_points=None))]
    return week, prior


def test_utility_is_bounded_and_market_specific():
    week, prior = fixture()
    def delta(left):
        result = adjust(week, prior, False, left)
        assert result["constructors"] == week["constructors"]
        return result["drivers"][0]["points"] - 20
    assert delta(1) == 0
    assert delta(2) == pytest.approx(.1)
    assert delta(2) < delta(5) == delta(20)
    assert (week, prior) == fixture()


def test_same_season_only_and_no_current_settlement():
    week, prior = fixture()
    week["season"] = 2026
    prior[0]["A"].update(season=2025, round=24)
    assert adjust(week, prior, True, 5) == week
    prior[0]["A"].update(season=2026, round=2)
    with pytest.raises(ValueError, match="chronological"):
        adjust(week, prior, False, 5)


def test_prior_season_boundary():
    week, prior = fixture()
    old = dict(A=dict(prior[0]["A"], season=2025, round=24, price_change=-2))
    assert adjust(week, [old, *prior], False, 5) == adjust(week, prior, False, 5)
