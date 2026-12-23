from copy import deepcopy

import pytest

from scripts import eb55, phase3, phase3_report, p3_local


def test_primary_factorial_is_complete_and_supplement_independent():
    arms = phase3.policies()
    assert len(arms) == 12
    assert len(set(arms.values())) == 11
    assert {tuple(x is not None for x in variants) for variants in arms.values()} == {
        (a,b,c) for a in (0,1) for b in (0,1) for c in (0,1)}
    assert not set(arms).intersection(p3_local.ARMS)


def test_projection_may_only_adjust_points():
    base = dict(drivers=[dict(code="A", price=10, points=3)], constructors=[])
    for changes in (dict(code="B"), dict(price=11), dict(points=float("nan"))):
        updated = deepcopy(base)
        updated["drivers"][0].update(changes)
        with pytest.raises(ValueError):
            phase3.checked_projection(base, updated)
    updated = deepcopy(base)
    updated["drivers"][0]["points"] = 1
    assert phase3.checked_projection(base, updated) == updated


def test_opening_cannot_fit_next_week_results():
    asset = dict(code="A", asset_type="driver", season=2026, round=1)
    with pytest.raises(ValueError, match="crosses lock"):
        eb55.project("eb_plain", [asset], [{"A": dict(asset, round=2, actual_points=1000)}], False)


def test_local_tilt_is_bounded_and_neutral_at_median():
    values = dict(A=1, B=10, C=100)
    adjusted = p3_local.tilt(values, dict.fromkeys(values, 10))
    assert adjusted == pytest.approx(dict(A=.85, B=10, C=115))


def test_error_checks_price_and_identity_before_scoring():
    row = dict(projection=dict(drivers=[dict(code="A", price=12, points=4)],
                               constructors=[dict(code="X", price=3, points=12)]))
    market = dict(drivers=[dict(abbreviation="A", price=12, isActive=True, totalPoints=10)],
                  constructors=[dict(abbreviation="X", price=3, totalPoints=10)])
    assert phase3_report.errors(row, market) == dict(drivers=6, constructors=2)
    market["drivers"][0]["price"] += 1
    with pytest.raises(ValueError, match="Price"):
        phase3_report.errors(row, market)
    market["drivers"][0]["isActive"] = False
    with pytest.raises(ValueError, match="field"):
        phase3_report.errors(row, market)
