from copy import deepcopy

import pytest

from scripts.p5_adaptive import POLICIES, select


def pair(rnd):
    form = dict(round=rnd, event=str(rnd), season=2026)
    ridge = dict(form)
    for kind, codes in (("drivers", "ABCDEF"), ("constructors", "XYZ")):
        form[kind] = [dict(code=c, price=10, points=i) for i, c in enumerate(codes)]
        ridge[kind] = [dict(code=c, price=10, points=i) for i, c in enumerate(reversed(codes))]
    return form, ridge


@pytest.mark.parametrize("policy", POLICIES)
def test_per_market_choice_with_fallback_and_no_mutation(policy):
    form, ridge = pair(8)
    original = deepcopy((form, ridge))
    actual = dict(A=6, B=5, C=4, D=3, E=2, F=1, X=1, Y=2, Z=3)
    assert select(policy, form, ridge, []) == form
    first = (*pair(2), actual)
    result = select(policy, form, ridge, [first])
    assert result["drivers"] == ridge["drivers"]
    assert result["constructors"] == form["constructors"]
    result["drivers"][0]["points"] = -999
    result["constructors"].clear()
    assert (form, ridge) == original
    second = (*pair(5), {c: -v for c, v in actual.items()})
    assert select(policy, form, ridge, [first, second]) == form


@pytest.mark.parametrize("policy", POLICIES)
def test_forbid_leakage_and_incomplete_settlement(policy):
    form, ridge = pair(7)
    actual = dict.fromkeys("ABCDEFXYZ", 1)
    first = (*pair(3), actual)
    for history in ([first, first], [(*pair(7), actual)], [(*pair(8), actual)], [first, (*pair(2), actual)]):
        with pytest.raises(ValueError, match="chronological"):
            select(policy, form, ridge, history)
    with pytest.raises(ValueError, match="settlement"):
        select(policy, form, ridge, [(*pair(4), {})])
    older = pair(3)
    for week in older:
        week["season"] = 2025
    with pytest.raises(ValueError, match="same-season"):
        select(policy, form, ridge, [(*older, actual)])


def test_value_and_full_ranking_can_disagree():
    form, ridge = pair(8)
    actual = dict(A=7, B=2, C=3, D=4, E=5, F=6, X=0, Y=0, Z=0)
    history = [(*pair(3), actual)]
    assert select("adaptive_rank", form, ridge, history) == form
    assert select("adaptive_value", form, ridge, history)["drivers"] == ridge["drivers"]
    ridge["drivers"][0]["price"] = 19
    with pytest.raises(ValueError, match="prices differ"):
        select("adaptive_value", form, ridge, history)
