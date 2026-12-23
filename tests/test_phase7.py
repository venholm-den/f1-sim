import pytest

from scripts.phase7 import ewma, select


def test_ewma_clips_before_updating():
    assert ewma([], -10, 40) is None
    assert ewma([500, -100], -10, 40) == pytest.approx(27.5)


def test_boost_respects_history_and_triple():
    week = dict(season=2026, round=2, drivers=[dict(code=c, points=i) for i,c in enumerate("ABC")])
    team = dict(drivers=list("ABC"), boost="B", triple="C")
    prior = [{c: dict(season=2026, round=1, actual_points=5, sprint_points=None) for c in "ABC"}]
    forecasts = {1:dict(A=12,B=15,C=3), 2:dict(A=0,B=0,C=999)}
    assert select("claude", team, week, prior, False, "A", forecasts) == ("A", "C")
    assert select("qwen", team, week, prior, False, "A", forecasts) == ("A", "B")
    prior[0]["A"]["round"] = 2
    with pytest.raises(ValueError):
        select("qwen", team, week, prior, False, "A", forecasts)


def test_inactive_sale_shortfall():
    from scripts.p7_stress import first_shortfall

    raw = {"seasonResult": {"raceResults": {
        "1": dict(drivers=[dict(abbreviation="A", isActive=True, price=10, priceChange=-1)], constructors=[]),
        "2": dict(drivers=[dict(abbreviation="A", isActive=False, price=8)], constructors=[])}}}
    path = [dict(round=n, start=dict(current=held), chip=None, lineup=dict(cost=cost), fix=None)
            for n, held, cost in [(1, [], 100), (2, ["A"], 9)]]
    assert first_shortfall(path, raw, "archive") == (2, 1, "R2 A")
    assert first_shortfall(path, raw, "continuity") == (0, 0., "R2 A")
