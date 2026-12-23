import pytest

from scripts.p8_select import choose


def pair(year, rnd, result):
    def week(points):
        return dict(round=rnd, drivers=[dict(code="A", price=10, points=points)],
                    constructors=[dict(code="B", price=20, points=points)])
    return year, rnd, week(0), week(10), dict(A=result, B=result)


def test_cold_start_and_market_weight():
    assert choose(2026, 2, []) == "pace_fixed"
    tie = pair(2025, 8, 5)
    assert choose(2026, 2, [tie]) == "pace_fixed"
    tie[-1]["A"] = 10
    tie[-1]["B"] = 0
    assert choose(2026, 2, [tie]) == "local_yield_flex"


def test_history_decays_across_rounds_and_seasons():
    recent = pair(2026, 4, 3)
    assert choose(2026, 5, [pair(2025, 23, 10), recent]) == "pace_fixed"
    assert choose(2026, 5, [pair(2026, 2, 10), recent]) == "local_yield_flex"
    assert choose(2026, 5, [pair(2026, 2, 8), recent]) == "pace_fixed"


def test_reject_leakage_and_unmatched_observations():
    a, b = pair(2025, 4, 5), pair(2026, 2, 3)
    for history in ([b, a], [a, a], [pair(2026, 1, 0)], [pair(2026, 3, 0)], [pair(2027, 2, 0)]):
        with pytest.raises(ValueError, match="chronological"):
            choose(2026, 3, history)
    a[-1]["A"] = float("nan")
    with pytest.raises(ValueError, match="settlement"):
        choose(2026, 3, [a])
    b[2]["round"] = 3
    with pytest.raises(ValueError, match="origin"):
        choose(2026, 3, [b])
