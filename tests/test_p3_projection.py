from copy import deepcopy

import pytest

from scripts.p3_projection import POLICIES, project


def fixture():
    quote = [dict(asset_type=kind, asset_id=code, code=code, price=10., season=2026, round=3)
             for kind, codes in (("driver", "AB"), ("constructor", "XY")) for code in codes]
    week = {"event": "Test", "drivers": [], "constructors": []}
    for asset in quote:
        week[asset["asset_type"] + "s"].append(dict(code=asset["code"], price=10., points=12.))
    prior = [{a["code"]: dict(a, round=n, race_points=(-12 if a["code"] in "AX" else 10),
                              qualifying_points=1, actual_points=5 * n, sprint_points=None)
              for a in quote} for n in (1, 2)]
    return week, quote, prior


@pytest.mark.parametrize("policy", POLICIES)
def test_strict_lock_and_field_order(policy):
    week, quote, prior = fixture()
    for fields in (prior[::-1], prior * 2, prior + [{"A": quote[0]}]):
        with pytest.raises(ValueError):
            project(policy, week, quote, fields, False)
    with pytest.raises(ValueError):
        project(policy, week, quote + [dict(quote[0], round=4)], prior, False)


@pytest.mark.parametrize("policy", POLICIES)
def test_price_only_and_current_outcomes_ignored(policy):
    week, quote, prior = fixture()
    assert project(policy, week, quote, [], False) == week
    original = deepcopy((week, quote, prior))
    got = project(policy, week, quote, prior, False)
    assert (week, quote, prior) == original
    assert got == project(policy, week, [dict(a, actual_points=999, race_points=999)
                                       for a in quote], prior, False)
    assert got["event"] == "Test"
    for key in ("drivers", "constructors"):
        expected = [14., 10.] if policy == "pred_recovery" else [11., 11.]
        assert got[key] == [dict(a, points=v) for a, v in zip(week[key], expected, strict=True)]


def test_ridge_sprint_target_normalised_and_bonus_added_once():
    week, quote, prior = fixture()
    for row in prior[-1].values():
        row.update(sprint_points=4., actual_points=14.)
    base = project("pred_ridge", week, quote, prior, False)
    sprint = project("pred_ridge", week, quote, prior, True)
    for kind in ("drivers", "constructors"):
        assert base[kind][0]["points"] == 11.
        assert sprint[kind][0]["points"] == 11. + (2.5 + 4.) / 4
