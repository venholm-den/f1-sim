from datetime import datetime

import pytest

from scripts import phase2_accuracy as study


def test_stage_fallback_and_equal_blend():
    base = {"ALB": 12.0}
    source = {"FP3": {"points": {"ALB": 6.0}}}
    assert study.challenger(base, "FP3", source) == {"ALB": 9.0}
    assert study.challenger(base, "FP1", source) == base
    assert study.challenger(base, "FP3", {}) == base
    assert base == {"ALB": 12.0}


def test_mae_weekend_weight_and_duplicates():
    rows = [dict(round=1, err=study.mae({"A": 1, "B": 2}, {"B": 1, "A": 2})),
            dict(round=2, err=study.mae({"A": 3}, {"A": 0}))]
    assert study.aggregate(rows, ["err"]) == dict(rounds=[1, 2], n=2, err=2)
    with pytest.raises(ValueError, match="Duplicate"):
        study.aggregate(rows + rows, ["err"])
    with pytest.raises(ValueError, match="identities"):
        study.mae({"A": 1}, {"B": 1})


@pytest.mark.parametrize("rows", [[dict(code="A", pts=float("nan"))], [dict(code="A", pts=1)] * 2])
def test_bad_vectors(rows):
    with pytest.raises(ValueError, match="field"):
        study.vector(rows, {"A"}, "code", "pts")


def test_frozen_stage_matching_and_strict_proxy(tmp_path):
    lock = datetime.fromisoformat("2026-10-03T07:45:00+00:00")
    event = dict(name="Bahrain", roundNumber=16, sprint=False)

    def make(minute, text):
        folder = tmp_path / str(minute)
        folder.mkdir()
        path = folder / "simulation_summary.csv"
        path.write_text(text)
        context = dict(year=2026, round=16, event="Bahrain", session="FP3",
                       data_cutoff_utc="2026-10-03T07:01:00+00:00")
        manifest = dict(context=context, created_at_utc=f"2026-10-03T07:{minute}:00+00:00",
                        category="prospective", files={path.name: study.u.digest(path)})
        pointer = folder / "manifest.json"
        pointer.write_text("fixture")
        return pointer, manifest

    header = "Driver,avg_fantasy_points\n"
    entries = [make(10, header+"ALB,1"), make(15, header+"ALB,2"), make(20, header+"RUS,2"),
               make(25, "Driver\nALB"), make(45, header+"ALB,10")]
    found, skipped = study.frozen(entries[::-1], event, lock, {"ALB"})
    assert found["FP3"]["points"] == {"ALB": 2}
    assert [row["reason"] for row in skipped] == ["Driver mismatch", "No Fantasy projection"]
    assert study.frozen(entries, dict(event, sprint=True), lock, {"ALB"}) == ({}, [])
    entries[0][1]["files"]["simulation_summary.csv"] = "changed"
    with pytest.raises(ValueError, match="Changed"):
        study.frozen(entries, event, lock, {"ALB"})
