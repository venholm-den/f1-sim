from datetime import datetime
from hashlib import sha256
import json

import pytest

from scripts import p7_coverage as audit


def test_frozen_forecast_requires_exact_identity_roster_and_prior_creation(tmp_path):
    event = dict(name="GP", sprint=False, roundNumber=7)
    lock = datetime.fromisoformat("2026-05-01T14:00:00+00:00")
    summary = tmp_path / "simulation_summary.csv"
    summary.write_text("Driver,avg_fantasy_points\nAAA,20\n")
    manifest = tmp_path / "manifest.json"
    data = dict(category="prospective", created_at_utc="2026-05-01T13:55:00+00:00",
                context=dict(event="GP", round=7, session="FP3", year=2026,
                             data_cutoff_utc="2026-05-01T13:54:00+00:00"),
                files={summary.name: sha256(summary.read_bytes()).hexdigest()})

    def candidate(active):
        manifest.write_text(json.dumps(data))
        return audit.drivers(manifest, 2026, event, lock, active)

    assert candidate({"AAA"})[1] == "FP3"
    assert candidate({"AAA", "BBB"}) is None
    data["created_at_utc"] = lock.isoformat()
    assert candidate({"AAA"}) is None
    data["created_at_utc"] = "2026-05-01T13:50:00+00:00"
    assert candidate({"AAA"}) is None
    data["created_at_utc"] = "2026-05-01T13:55:00+00:00"
    summary.write_text("Driver,avg_fantasy_points\nAAA,30\n")
    with pytest.raises(ValueError, match="checksum"):
        candidate({"AAA"})


def test_untimed_practice_cannot_fill_gap(monkeypatch):
    monkeypatch.setattr(audit.expanded_history, "session", lambda *args: (None, "stage_only"))
    row = audit.practice({"FP1": [("archive", None)]}, dict(name="GP", sprint=True), None, [], set())
    assert row[1] == ""
    assert "No UTC" in row[-1]
