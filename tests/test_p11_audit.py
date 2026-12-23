import pandas as pd
import pytest

from scripts.p11_audit import check_control, summarize


def test_control_detects_offsetting_round_errors():
    reference = pd.DataFrame([dict(arm="recent", year=2026, scenario="archive", common=False,
                                   round=n, net=n) for n in (1, 2)])
    check_control(reference.iloc[::-1], reference)
    with pytest.raises(ValueError, match="control drift"):
        check_control(reference.assign(net=[2, 1]), reference)


def test_all_prices_and_both_rosters_must_pass():
    frame = pd.DataFrame([
        dict(arm=arm, year=year, scenario=mode, common=common, net=6101 if arm == "recent" else 6200)
        for arm in ("recent", "candidate") for year in (2024, 2025, 2026)
        for common in ([False, True] if year == 2026 else [False])
        for mode in ("archive", "original", "continuity")])
    assert summarize(frame).loc["candidate", "pass_all"]
    mask = (frame.arm == "candidate") & (frame.scenario == "archive")
    frame.loc[mask & frame.common, "net"] = 6199
    scores = summarize(frame)
    assert not scores.loc["candidate", "pass_all"]
    assert scores.loc["candidate", "2026_archive_shared_delta"] == 98
    frame.loc[mask & frame.common, "net"] = 6200
    frame.loc[mask & (frame.year == 2025), "net"] = 6100
    assert not summarize(frame).loc["candidate", "pass_all"]
