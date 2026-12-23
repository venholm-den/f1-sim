from copy import deepcopy

import pytest

from scripts.p6_forecast import adjust


def week():
    return dict(season=2026, round=4, drivers=[dict(code=c, points=10.) for c in "ABC"],
                constructors=[dict(code="X", points=20.)])


def field(rnd, a=12, q=5):
    return {code: dict(asset_type="driver", season=2026, round=rnd,
                       qualifying_points=q, race_points=race, actual_points=q + race)
            for code, race in (("A", a), ("B", 12))}


def test_risk_and_pace():
    base = week()
    prior = [field(1, -10), field(2), field(3)]
    original = deepcopy((base, prior))
    result = adjust(base, prior, False)
    a, b, c = result["drivers"]
    assert a["points"] < b["points"]
    assert c["points"] == 10
    assert result["constructors"] == base["constructors"]
    assert adjust(base, prior, True)["drivers"][1]["points"] > b["points"]
    assert adjust(base, [field(3, q=10)], False)["drivers"][0]["points"] > 10
    assert (base, prior) == original


def test_history():
    base = week()
    assert adjust(base, [], False) == base
    assert adjust(dict(base, season=2027), [field(3)], False)["drivers"] == base["drivers"]
    for prior in ([field(4)], [field(5)], [field(3), field(3)], [field(3), field(1)]):
        with pytest.raises(ValueError):
            adjust(base, prior, False)
    del base["season"]
    assert adjust(base, [field(3)], False)["drivers"][0]["points"] > 10
    with pytest.raises(ValueError):
        adjust(base, [field(4)], False)


def test_only_losses_keep_base_for_that_driver():
    result = adjust(week(), [field(1, -10), field(2, -15)], False)
    assert result["drivers"][0] == week()["drivers"][0]
