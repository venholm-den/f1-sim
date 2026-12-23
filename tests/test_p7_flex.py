import pytest

from scripts.p7_flex import adjust


def test_budget_pressure_horizon_and_transfers():
    week = dict(season=2026, round=2, drivers=[dict(price=10, points=12)],
                constructors=[dict(price=20, points=30)])
    prior = [dict(A=dict(season=2026, round=1, price_change=-.5))]
    def run(bank=0, free=2, left=7):
        state = dict(bank=bank, free_transfers=free, rounds_left=left)
        return adjust(week, state, prior, True)
    assert run()["drivers"][0]["points"] == 8
    assert run()["constructors"][0]["points"] == 22
    assert run(bank=.5)["drivers"][0]["points"] == 10
    assert run(free=3)["drivers"][0]["points"] == pytest.approx(12 - 8/3)
    assert run(left=2)["drivers"][0]["points"] == 11
    assert run(left=1) == run(bank=1) == week
    assert week["drivers"][0]["points"] == 12


def test_season_boundary_and_lock():
    week = dict(season=2026, round=2, drivers=[dict(price=10, points=12)], constructors=[])
    state = dict(bank=0, free_transfers=2, rounds_left=4)
    old = dict(A=dict(season=2025, round=24, price_change=.8))
    last = dict(A=dict(season=2026, round=1, price_change=0))
    assert adjust(week, state, [old, last], False) == week
    for history in ([last, old], [last, last], [dict(A=dict(season=2026, round=2))]):
        with pytest.raises(ValueError, match="chronological"):
            adjust(week, state, history, False)
