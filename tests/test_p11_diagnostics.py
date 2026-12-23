import pandas as pd
import pytest

from scripts.p11_audit import check_coverage
from scripts.p11_diagnostics import decompose


def test_level_vs_driver():
    group = pd.DataFrame(dict(manifest=["abc"] * 2, code=["A", "B"], outcome=[1, 0],
                              simulator=[.5, .5], candidate=[1, 0]))
    result = decompose(group)
    assert result["level"] == 0 and result["driver"] == .25
    result = decompose(group.assign(simulator=0., candidate=.5))
    assert result["driver"] == 0 and result["level"] == .25
    with pytest.raises(ValueError):
        decompose(group.assign(manifest=["abc", "xyz"]))


def test_missing_or_duplicate_score_fails_coverage():
    frame = pd.DataFrame([dict(arm="recent", year=y, scenario=s, common=c, round=r, net=0)
                          for y in [2024, 2025, 2026] for s in ["archive", "original", "continuity"]
                          for c in ([True, False] if y == 2026 else [False])
                          for r in range(1, 24 if y == 2026 else 25)])
    check_coverage(frame, ["recent"])
    with pytest.raises(ValueError):
        check_coverage(frame.assign(net=float("nan")), ["recent"])
    with pytest.raises(ValueError):
        check_coverage(pd.concat([frame.iloc[:-1], frame.iloc[:1]]), ["recent"])
