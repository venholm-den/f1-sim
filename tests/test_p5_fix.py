import pytest

from scripts import p5_fix


def driver(n, points, code):
    return dict(season=2026, round=n, asset_id=code, code=code, asset_type="driver",
                price=12, qualifying_points=0, race_points=points)


def test_use_classification_before_race_only(monkeypatch):
    positions = {(n, c): str(i) for n in (1, 2, 3) for i, c in enumerate("AB", 1)}
    monkeypatch.setattr(p5_fix, "_positions", lambda year: positions)
    prior = [dict(A=driver(n, 12, "A"), B=driver(n, 1, "B")) for n in (1, 2)]
    field = [driver(3, None, code) for code in "AB"]
    prediction = p5_fix.predict(field, prior)
    assert prediction["A"] > prediction["B"]
    polluted = [dict(a, race_points=999, actual_points=-999, racePosition=1) for a in field]
    assert prediction == p5_fix.predict(polluted, prior)
    with pytest.raises(ValueError, match="chronological"):
        p5_fix.predict(field, prior + [{"A": field[0]}])
    positions[3, "A"] = "NC"
    assert p5_fix.predict(field, prior)["A"] < prediction["A"]
    del positions[3, "A"]
    assert p5_fix.predict(field, prior) is None


def test_fix_time_and_threshold():
    event = dict(start_times=dict(qualifying="2026-01-01T11:00:00Z",
                                  race="2026-01-01T13:00:00Z"), sprint=False)
    assert p5_fix.after_qualifying({}, event, [], [], {}) is None
    assert p5_fix.threshold(None, 1) is None
    assert p5_fix.threshold(0, 1) == 0
    assert 5 < p5_fix.threshold(5, 2) < p5_fix.threshold(5, 20) < 10
