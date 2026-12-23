import json
from math import sqrt

import pytest

from scripts import p10_report, p10_track
from src.app_services.season_comparison import comparison, validation


def test_bundled_comparison(tmp_path):
    data = comparison(tmp_path)
    assert data["live"] == {"status": "pending", "rounds": 0, "scores": []}
    assert data["source"] == p10_report.PIN
    assert len(data["paths"]) == 12
    for key, strategies in data["paths"].items():
        assert strategies.keys() == p10_report.LABELS.keys()
        for weekends in strategies.values():
            assert len(weekends) == len(data["events"][key[:4]])
        if key.startswith("2026"):
            expected = 6141 if key.endswith("_shared") else 6101
            assert sum(row[0] for row in strategies["recent"]) == expected


def test_paired_error_preserves_year_boundaries_and_gaps():
    independent = sqrt(2) / 2
    assert p10_report.paired_error({(2025, 1): 1, (2026, 2): -1}) == independent
    assert p10_report.paired_error({(2026, 1): 1, (2026, 4): -1}) == independent
    assert p10_report.paired_error({(2026, 1): 1, (2026, 2): -1}) < independent


def test_validation_rechecks_all_pairs(tmp_path, monkeypatch):
    index = tmp_path / "outputs/phase10/validation/pairs.json"
    index.parent.mkdir(parents=True)
    pair = dict(snapshot="../snapshots/abc.json",
                result="../../../data/fantasy_market/captures/test/manifest.json")
    event = dict(year=2027, round=1, synthetic=False, market="driver", scope="weekend", error=-2)
    monkeypatch.setattr(p10_track, "score", lambda *_: [event])
    index.write_text(json.dumps([pair]))
    result = validation(tmp_path)
    assert result["status"] == "verified"
    assert result["scores"][0]["mae"] == 2
    event["synthetic"] = True
    assert validation(tmp_path)["status"] == "invalid"
    event["synthetic"] = False
    for invalid in ([pair, pair], [dict(pair, snapshot="../demo/test.json")], []):
        index.write_text(json.dumps(invalid))
        assert validation(tmp_path) == dict(status="invalid", rounds=0, scores=[])
