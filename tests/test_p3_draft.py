from copy import deepcopy
from math import log2

import pytest

from scripts.p3_draft import POLICIES, project


@pytest.fixture
def market():
    drivers = [dict(code=c, points=10, price=p) for c, p in zip("ABCD", (5, 10, 10, 30))]
    constructors = [dict(code="X", points=30, price=15), dict(code="Y", points=50, price=25)]
    quote = []
    for row in drivers + constructors:
        code = row["code"]
        team = "X" if code in "AB" else "Y"
        driver = row in drivers
        quote.append(dict(season=2030, round=1, asset_id=f"{team}_{code}" if driver else code,
                          code=code, price=row["price"], asset_type="driver" if driver else "constructor"))
    return dict(drivers=drivers, constructors=constructors, event="Example"), quote


def test_team_shares_reconcile_independently(market):
    week, quote = market
    result = project("draft_team", week, quote, [], False)
    assert [d["points"] for d in result["drivers"]] == [7.5, 10, 8.125, 14.375]
    assert [c["points"] for c in result["constructors"]] == [35, 45]
    assert result["event"] == week["event"]


def test_flex_counts_only_affordable_nearby_substitutions(market):
    week, quote = market
    result = project("draft_flex", week, quote, [], True)
    # Median gap is 5. Both 10s can switch to each other or the 5.
    assert [d["points"] for d in result["drivers"]] == [10, 10 + log2(3)/2, 10 + log2(3)/2, 10]


@pytest.mark.parametrize("policy", POLICIES)
def test_no_mutation_or_outcome_access(policy, market):
    week, quote = market
    original = deepcopy(market)
    result = project(policy, week, quote, [], False)
    assert market == original
    altered = [dict(row, actual_points=999, price_change=-1) for row in reversed(quote)]
    assert project(policy, week, altered, [object()], True) == result
    quote[-1]["round"] = 2
    with pytest.raises(ValueError, match="Opening"):
        project(policy, week, quote, [], False)


@pytest.mark.parametrize("key, value", [("asset_id", "Y_A"), ("asset_id", "X_D"), ("price", 0)])
def test_inconsistent_market_rejected(key, value, market):
    week, quote = market
    quote[0][key] = value
    with pytest.raises(ValueError):
        project("draft_team", week, quote, [], False)
