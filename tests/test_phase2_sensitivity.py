import pytest

from scripts.phase2_sensitivity import boosts, sensitivity


def test_year_influence_and_round_concentration():
    rows = [dict(year=year, round=n, combo_joint=100, form_own=100+delta)
            for year, n, delta in [(2025, 1, -3), (2026, 1, 7), (2026, 2, -1), (2026, 3, 0)]]
    assert sensitivity(rows)[2026] == dict(delta=6, excluding_year=-3, wins=1, ties=1,
                                           losses=1, excluding_best_round=-1)
    with pytest.raises(ValueError, match="Duplicate"):
        sensitivity(rows + rows)
    with pytest.raises(ValueError, match="Missing"):
        sensitivity(rows[:2] + rows[3:])


def test_only_held_drivers_can_be_boosted_and_settlement_is_separate():
    drivers = "ABCDEF"
    source = dict(round=8, hybrid=dict(zip(drivers, [2, 1, 0, 0, 0, 9])),
                  candidate=dict(zip(drivers, [1, 2, 2, 0, 0, 9])),
                  actual=dict(zip(drivers, [12, 6, 19, 0, 0, 55])))
    row = dict(policy="form_own", timing="timed", round="8", chip="", fix="", triple="",
               drivers="C B A D E", boost="A", bonus="12")
    assert boosts([source], [row])[8] == dict(archived="A", hybrid="A", candidate="B", delta=-6)
    for problem in (dict(bonus=99), dict(chip="limitless"), dict(boost="F"), dict(timing="missing")):
        with pytest.raises(ValueError):
            boosts([source], [{**row, **problem}])
