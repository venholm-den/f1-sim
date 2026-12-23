import pytest

from scripts.p9_select import choose


def pair(rnd, outcome=4, year=2026):
    def forecast(n):
        return dict(round=rnd, drivers=[dict(code="D", points=n, price=20)],
                    constructors=[dict(code="T", points=n, price=10)])
    return year, rnd, forecast(0), forecast(10), dict(D=outcome, T=outcome)


def test_recent_majority_and_reset():
    history = [pair(2), pair(3), pair(4, 10)]
    assert choose(2026, 2, []) == "local_yield_flex"
    assert choose(2026, 4, history[:2]) == "local_yield_flex"
    assert choose(2026, 7, history) == "pace_fixed"
    assert choose(2026, 8, history) == "local_yield_flex"
    assert choose(2027, 5, history + [pair(2, year=2027)]) == "local_yield_flex"


def test_tie_and_slot_weighting():
    history = [pair(r, 5) for r in range(2, 5)]
    assert choose(2026, 5, history) == "local_yield_flex"
    for item in history:
        item[-1].update(D=0, T=10)
    assert choose(2026, 5, history) == "pace_fixed"


def test_reject_invalid_pairs():
    for rows in ([pair(2), pair(2)], [pair(4), pair(3)], [pair(5)], [pair(6)], [pair(1)]):
        with pytest.raises(ValueError, match="chronological"):
            choose(2026, 5, rows)
    with pytest.raises(ValueError, match="settlement"):
        choose(2026, 5, [pair(3, float("nan"))])
    row = pair(2)
    row[2]["round"] = row[3]["round"] = 3
    with pytest.raises(ValueError, match="origin"):
        choose(2026, 5, [row])
