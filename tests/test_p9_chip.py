from copy import deepcopy

import pytest

from scripts.p9_chip import adjust


def fixture():
    week = dict(season=2026, round=2, drivers=[dict(code=c, points=10) for c in "ABC"], constructors=[])
    prior = [{"B": dict(season=2026, round=1, actual_points=20, sprint_points=6)}]
    team = dict(drivers=["A", "B"], constructors=[], boost="A", triple=None, chip=None, penalty=-10)
    options = [
        dict(chip="triple_boost", available=True, lineup=dict(team, chip="triple_boost", triple="B")),
        dict(chip="limitless", available=True, lineup=dict(team, chip="limitless", drivers=["A","C"], penalty=0)),
    ]
    report = dict(played=1, used=[], rounds_left=2, baseline=team, alternatives=options)
    calendar = dict(gains=[dict(triple_boost=8, limitless=4), dict(triple_boost=20, limitless=10)])
    return report, calendar, week, prior


def test_reprice_and_schedule_without_mutation():
    args = fixture()
    original = deepcopy(args)
    result = adjust(*args, False)
    assert result["gains"][0]["triple_boost"] == pytest.approx(2 * 74 / 7)
    assert result["gains"][0]["limitless"] == pytest.approx(20 - 74 / 7)
    assert result["chips"] == ["triple_boost", "limitless"]
    assert adjust(*args, True)["gains"][0]["triple_boost"] == pytest.approx(2 * 77.5 / 7)
    result["gains"][1].clear()
    assert args == original


def test_chronology_and_spent_chip():
    report, calendar, week, prior = fixture()
    report["used"] = ["triple_boost"]
    report["alternatives"][0].update(available=False, lineup=None)
    del calendar["gains"][0]["triple_boost"]
    assert adjust(report, calendar, week, prior, False)["chips"] == [None, "limitless"]
    prior[0]["B"]["round"] = 2
    with pytest.raises(ValueError, match="lock"):
        adjust(report, calendar, week, prior, False)
