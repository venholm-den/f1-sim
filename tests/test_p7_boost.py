from copy import deepcopy

import pytest

from scripts.p7_boost import pick


def fixture():
    team = dict(chip=None, drivers=list("ABC"), boost="A", triple=None)
    week = dict(season=2026, round=4, drivers=[dict(code=c, points=p) for c, p in zip("ABC", (20, 19, 17))])
    prior = [dict(B=dict(asset_type="driver", season=2026, round=r, actual_points=p,
                         sprint_points=None, protection=0)) for r, p in enumerate((-20, 24, 25), 1)]
    return team, week, prior


def test_boost_order_and_autopilot():
    team, week, prior = fixture()
    original = deepcopy((team, week, prior))
    assert pick(team, week, prior, False) == ("B", None)
    assert pick(dict(team, chip="triple_boost", triple="C"), week, prior, False) == ("A", "B")
    assert pick(dict(team, chip="autopilot"), week, prior, False) == ("A", None)
    assert (team, week, prior) == original


def test_sprint_and_no_negative():
    team, week, prior = fixture()
    for field in prior:
        field["B"].update(sprint_points=0, protection=5)
    assert pick(team, week, prior, False) == ("A", None)
    assert pick(team, week, prior, True) == ("B", None)
    assert pick(dict(team, chip="no_negative"), week, prior, False) == ("B", None)


def test_cutoff_and_cold_start():
    team, week, prior = fixture()
    assert pick(team, week, [], False) == ("A", None)
    assert pick(team, dict(week, season=2027), prior, False) == ("A", None)
    with pytest.raises(ValueError):
        pick(team, dict(week, round=3), prior, False)
    with pytest.raises(ValueError):
        pick(team, week, prior[::-1], False)
