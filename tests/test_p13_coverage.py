import pandas as pd
import pytest

from scripts.p13_coverage import driver_points, eligible


def test_prelock_strict_and_format_specific():
    lock = pd.Timestamp("2026-10-10T09:00:00Z")
    before = lock - pd.Timedelta(seconds=1)
    assert eligible("FP3", False, before, lock)
    assert not eligible("FP3", False, lock, lock)
    assert not eligible("Q", False, before, lock)
    assert eligible("SQ", True, before, lock)
    assert not eligible("SQ", False, before, lock)
    assert not eligible("S", True, before, lock)


def test_exact_driver_coverage_and_points():
    frame = pd.DataFrame({"Driver":["A","B"],"avg_fantasy_points":[-4,22]})
    assert driver_points(frame, {"A","B"}) == ({"A":-4,"B":22},"")
    assert not driver_points(frame, {"A","C"})[0]
    assert not driver_points(frame.drop(columns="avg_fantasy_points"), {"A","B"})[0]
    assert not driver_points(frame.assign(avg_fantasy_points=float("nan")), {"A","B"})[0]
    with pytest.raises(ValueError):
        driver_points(frame.assign(Driver="A"), {"A"})
