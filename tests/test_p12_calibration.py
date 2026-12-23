import pytest

from scripts.p12_calibration import calibrate


def wave(n, outcome):
    return (2025, n), [("AAA", 1, 0, 0, outcome), ("BBB", 0, 1, 0, outcome)]


def test_calibration_only_uses_completed_weekends():
    initial = calibrate([wave(1, 10), wave(2, 30), wave(3, 100)])
    changed = calibrate([wave(1, 10), wave(2, -30), wave(3, -100)])
    cols = ["risk", "practice"]
    assert initial.loc[:3, cols].equals(changed.loc[:3, cols])
    assert initial.loc[:1, cols].eq(0).all().all()
    assert initial.loc[2, "risk"] == pytest.approx(10 / 401)
    assert initial.loc[3, "practice"] == pytest.approx(10 / 401)
    assert changed.loc[4:, cols].eq(0).all().all()
    assert initial.loc[4, "risk"] == pytest.approx(40 / 402)


def test_saturation_and_missing_practice():
    result = calibrate([wave(1, 500), wave(2, 0)])
    assert result.risk.tolist() == [0, 0, 1, 0]
    assert result.practice.tolist() == [0, 0, 0, 1]


def test_reject_duplicate_and_nonfinite():
    with pytest.raises(ValueError, match="Out of order"):
        calibrate([wave(1, 1), wave(1, 2)])
    with pytest.raises(ValueError, match="Nonfinite"):
        calibrate([wave(1, float("nan"))])
