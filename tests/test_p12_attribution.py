import pytest

from scripts.p12_attribution import compare, components


def test_chip_changes_include_induced_roster_and_fee_waiver():
    baseline = dict(drivers=["A", "B"], constructors=["C"], boost="A", penalty=-10)
    actual = dict(A=20, B=-5, C=10)
    parts = components(baseline, actual, 35, 80, 0)
    assert parts == dict(roster=25, boost=20, fee=-10, chip=45, fix=0)
    assert components(baseline, actual, 35, 29, -6)["chip"] == 0
    with pytest.raises(ValueError, match="Ordinary"):
        components(baseline, actual, 55, 80, 0)


def test_comparison_enforces_same_resources_and_additivity():
    row = dict(year=2026, round=3, start=dict(bank=1, used=[]), held_boost="A", event="Trial",
               chip=None, lineup=dict(penalty=0), net=20, parts=dict(roster=15, boost=5, fee=0, chip=0, fix=0))
    alternate = dict(row, net=26, parts=dict(row["parts"], boost=11))
    assert compare(row, alternate)["boost"] == 6
    for change in [dict(held_boost="B"), dict(start=dict(bank=2, used=[])), dict(round=4)]:
        with pytest.raises(ValueError, match="Different"):
            compare(row, dict(alternate, **change))
    with pytest.raises(ValueError, match="Attribution"):
        compare(row, dict(alternate, net=27))

