from scripts.phase6 import flex, policies
from scripts.phase6_report import pick


def test_flex_is_capped_and_expires():
    week = dict(drivers=[dict(price=10, points=15)], constructors=[])
    assert flex(week, 1) == week
    assert flex(week, 5) == flex(week, 20)
    assert flex(week, 20)["drivers"][0]["points"] == 11
    assert week["drivers"][0]["points"] == 15
    assert len(policies()) == 11


def test_upsides_and_disagreement_guard():
    form = {c: dict(points=p, price=10) for c, p in zip("ABC", [22, 15, 0])}
    ridge = {c: dict(points=p, price=10) for c, p in zip("ABC", [22, 25, 42])}
    assert pick(form, ridge, "ABC", True, False) == "A"
    assert pick(form, ridge, "ABC", False, True) == "A"
    assert pick(form, ridge, "ABC", True, True) == "B"


def test_identical_forecasts_leave_boost_unchanged():
    pool = {c: dict(points=p, price=10) for c, p in zip("ABC", [10, 25, 20])}
    for sprint in (True, False):
        assert pick(pool, pool, "ABC", sprint, True) == pick(pool, pool, "ABC", sprint, False) == "B"
