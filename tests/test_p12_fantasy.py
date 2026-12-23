import pytest

from scripts import p12_fantasy as p, p12_rolling, p12_chips
from scripts.p12_calibration import calibrate


def test_price_moves_and_season_boundary():
    asset = dict(code="A", price=4, points=15)
    history = [{"A": {"price_change": x}} for x in (.2, .3, .1, .2, -2)]
    assert p.outlook(asset, history, 4, "claude") == pytest.approx(.2)
    assert p.outlook(asset, history, 4, "qwen") == pytest.approx(.075)
    assert p.outlook(asset, history[:2], 2, "growth") == 0
    for policy in p.ARMS:
        assert p.outlook(asset, history, 0, policy) == 0


def test_rolling_stops_before_chip_and_uses_prior_prices_only():
    week = dict(drivers=[dict(code="A", price=5, points=12)], constructors=[], round=1)
    history = [{"A": {"price_change": x}} for x in (-.1, -.2, -.4, -.8, -1.6)]
    events = {1: dict(sprint=False), 2: dict(sprint=True, name="Fixture")}
    path = p12_rolling.project(week, events, history, [None, None, "wildcard"], True)
    assert len(path) == 2
    assert path[1]["drivers"][0] == dict(code="A", price=4.6, points=15)
    assert week["drivers"][0]["price"] == 5
    assert p12_rolling.project(week, events, history, [None, "limitless"], True) == [week]


def test_triple_decision_is_once_only_and_does_not_change_original():
    plan = dict(chips=[None, "triple_boost"], gains=[dict(triple_boost=50), dict(triple_boost=51)])
    assert p12_chips.reconsider(plan, [], "timed_discount", 0, 2)["chips"] == ["triple_boost", None]
    assert p12_chips.reconsider(plan, ["triple_boost"], "timed_discount", 0, 2) is None
    assert p12_chips.reconsider(plan, [], "recent", 0, 2) is None
    assert plan["gains"][1]["triple_boost"] == 51


def test_duplicate_signals_do_not_break_ridge():
    rows = [((2026, n), [("A", 1., 1., 20., 25.)]) for n in range(1, 5)]
    frame = calibrate(rows)
    assert frame.risk_weight.between(0, 1).all()
    assert frame.practice_weight.tolist() == pytest.approx(frame.risk_weight.tolist())
