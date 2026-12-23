import pandas as pd
import pytest

from scripts import p11_pace as pace


def test_rank_gate_requires_timed_prelock_laps_and_coverage():
    lock = pd.Timestamp("2026-05-01T12:00Z")
    laps = pd.DataFrame(dict(Driver=["A", "A", "B", "C"],
                             CleanPushLap=[True, True, True, True],
                             LapStartUtc=["2026-05-01T10:00:00+00:00"] * 4,
                             LapTimeSeconds=[90, 85, 86, 88]))
    assert pace.lap_ranks(laps, lock, list("ABCD")) == {"A": 1, "B": 2.5, "C": 4}
    assert not pace.lap_ranks(laps, lock, list("ABCDE"))
    assert not pace.lap_ranks(laps.drop(columns="LapStartUtc"), lock, list("ABC"))
    for bad in (None, "2026-05-01T10:00:00", "2026-05-01T11:28:30Z", "2026-05-01T12:10:00Z"):
        laps.loc[0, "LapStartUtc"] = bad
        assert not pace.lap_ranks(laps, lock, list("ABC"))


def test_sprint_skips_same_weekend_practice():
    assert pace.practice(2026, 2, {"sprint": True}, {}, []) == ({}, "sprint_excluded")


def test_adjustments_and_fallback():
    base = {"A": 10, "B": 12}
    history = [((2025, 1), [dict(team="T", code="A", finish=3),
                            dict(team="T", code="B", finish=9)])]
    assert pace.adjustments("A", "T", "finish", base, [], [], None) == dict.fromkeys(pace.ARMS, 10)
    pred = pace.adjustments("A", "T", "finish", base, history, [4], (9, 5))
    assert pred == pytest.approx(dict(circuit=11, teammate=9, latest=8.5, progression=8.2))


def test_weekends_keep_equal_weight_and_practice_is_paired():
    frame = pd.DataFrame([dict(year=2025, round=r, eligible=r == 1, target="finish", actual=5,
                               phase10=5+r, **dict.fromkeys(pace.ARMS, 5))
                          for r in [1, 1, 2]])
    data = pace.report(frame)
    assert set(data.loc[data.scope == "all", "phase10"]) == {1.5}
    assert set(data.loc[data.scope == "paired_practice", "phase10"]) == {1}

