from copy import deepcopy

import pytest

from scripts import cc57_form, robust_phase2 as replay


def history():
    return {
        str(i): dict(code=str(i), asset_type="driver", price=10.0, season=2026,
                     round=1, race_points=points, qualifying_points=points,
                     actual_points=points * 2)
        for i, points in enumerate([-100, 1, 2, 3, 4])
    }


def test_robust_correction_does_not_change_settlement_or_other_asset_types():
    field = history()
    field["team"] = dict(field["0"], code="team", asset_type="constructor")
    original = deepcopy(field)
    clipped = replay.bounded(field, ("race_points",))
    assert field == original
    assert clipped["team"] == original["team"]
    assert clipped["0"]["race_points"] == pytest.approx(-21.6)
    assert sum(r["race_points"] for r in clipped.values()) == pytest.approx(-190)
    for code, row in clipped.items():
        assert row["actual_points"] == original[code]["actual_points"]
        assert row["qualifying_points"] == original[code]["qualifying_points"]


@pytest.mark.parametrize("value", [None, 1.0])
def test_incomplete_or_degenerate_field_is_unchanged(value):
    field = history()
    for row in field.values():
        row["race_points"] = value
    field["0"]["race_points"] = 500
    assert replay.bounded(field, ("race_points",)) == field


@pytest.mark.parametrize("policy", list(replay.PARAMS))
def test_overlapping_history_is_rejected(policy):
    with pytest.raises(ValueError, match="overlaps"):
        replay.project(policy, {}, [{"season": 2026, "round": 1}], [history()], False)


def test_control_replicates_original_and_ablation_changes_only_historical_correction():
    field = history()
    quote = [dict(r, round=2) for r in field.values()]
    week = dict(drivers=[dict(code="0", points=10, price=10)], constructors=[])
    args = (week, quote, [field], False)
    expected = cc57_form.project("form_own", *args)
    assert replay.project("form_own", *args) == expected
    both = replay.project("robust_both", *args)
    assert both["drivers"][0]["points"] > expected["drivers"][0]["points"]
    assert week["drivers"][0]["points"] == 10


def test_calendar_uses_current_estimates_preserving_next_week_and_eligibility():
    gains = [
        {"boost": 8, "final_fix": 3},
        {"boost": 0, "free": -1},
        {"boost": 4},
        {"boost": 30, "final_fix": 7},
    ]
    original = deepcopy(gains)
    adjusted = replay.adjust("calendar_horizon", gains, None, 4, {})
    assert gains == original
    assert adjusted[:2] == original[:2]
    assert adjusted[2] == {"boost": pytest.approx(8 - 4 / 3**0.5)}
    assert adjusted[3] == {"boost": 19, "final_fix": 7}
    assert replay.adjust("calendar_horizon", [], None, 23, {}) == []
