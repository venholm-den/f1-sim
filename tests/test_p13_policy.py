import pytest

from scripts import p13_policy as p
from scripts.p13_retention import retain


def test_supplement_rejects_incomplete_or_extra_drivers_and_leaves_constructors():
    week = dict(drivers=[dict(code="A", points=5)], constructors=[dict(code="B", points=15)])
    assert p.supplement(week, {}, .5) is week
    mixed = p.supplement(week, {"A": 11}, .5)
    assert mixed["drivers"][0]["points"] == 8
    assert mixed["constructors"] == week["constructors"]
    assert week["drivers"][0]["points"] == 5
    with pytest.raises(ValueError):
        p.supplement(week, {"A": 11, "C": 3}, .5)


def test_chip_deferral_requires_surplus_time_and_evidence():
    assert not p.defer(1, [30, 40], 4, 2)
    assert not p.defer(1, [30, 40, 50], 2, 2)
    assert not p.defer(30, [30, 40, 50], 4, 2)
    assert p.defer(29, [30, 40, 50], 4, 2)


def test_reversal_keeps_legal_budget_and_preserves_carry():
    week = dict(drivers=[dict(code=c, price=10, points=i) for i,c in enumerate("ABCDEF")],
                constructors=[dict(code=c,price=10,points=i) for i,c in enumerate("XYZ")])
    state = dict(current=list("ABCDEXY"), free_transfers=2)
    team = dict(drivers=list("ABCDF"), constructors=list("XZ"), boost="F", cost=70, budget=70,
                transfers=2, transfers_in=["F","Z"], transfers_out=["E","Y"], penalty=0, expected_net=18)
    loss, choice = p.alternative(team, state, week)
    assert loss == 1
    assert choice["transfers_in"] == ["F"] and choice["transfers_out"] == ["E"]
    assert choice["next_free"] == 3 and choice["next_bank"] == 0
    assert retain(team, state, week, 1) is None
    assert retain(team, state, week, 10, recent_buys=[]) is None
    assert retain(team, state, week, 10)["constructors"] == ["X","Y"]
    week["constructors"][1]["price"] += 1
    assert retain(team, state, week, 10) is None
    assert p.alternative(team, state, week)[1]["boost"] == "E"
    week["drivers"][4]["price"] += 1
    assert p.alternative(team, state, week) is None
