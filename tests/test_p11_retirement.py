import pytest

from scripts.p11_retirement import available, instant, paired, select_snapshots


def test_early_pre_cannot_see_prior_race():
    key = (2026, 16)
    prior = [(key, [{"dnf": 1}])]
    events = {key: ({"start_times":{"race":"2026-10-04T07:00:00Z"}},)}
    assert available(prior, events, instant("2026-10-04T07:02:00Z")) == []
    assert available(prior, events, instant("2026-10-05T07:00:00Z")) == prior


def test_time_requires_zone():
    with pytest.raises(ValueError):
        instant("2026-10-04T07:02:00")


def test_revision_cannot_double_count_or_erase_prelock():
    records = [dict(year=2026, round=1, source="repo", stage=stage, created=t, prelock=t < 5)
               for stage,t in [("Q",7), ("PRE",1), ("FP3",5), ("FP3",4), ("Q",6)]]
    result = select_snapshots(records)
    assert result[result.selected].created.tolist() == [1,5,7]
    assert result[result.last_prelock].created.tolist() == [4]


def test_retains_only_matched_known_results():
    rows = list(paired({"A":.2,"B":.2,"C":.3}, {"A":(0,.4),"C":(0,.5)},
                       {"A":1,"B":0,"C":float("nan")}))
    assert len(rows) == 1
    assert rows[0]["code"] == "A"
    assert rows[0]["brier_sim"] == pytest.approx(.64)
    assert rows[0]["brier_candidate"] == pytest.approx(.36)


@pytest.mark.parametrize("sim,p,y", [(1.01,.5,1), (.3,-.01,0), (.3,.5,2), (float("nan"),.5,0)])
def test_invalid_probabilities_fail_closed(sim,p,y):
    with pytest.raises(ValueError):
        list(paired({"A":sim},{"A":(0,p)},{"A":y}))

