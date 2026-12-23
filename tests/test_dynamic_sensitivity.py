import pytest

from scripts import dynamic_sensitivity as study


def test_horizons_and_archives(monkeypatch):
    calls = []

    def fake(year, *, horizon, archive):
        calls.append((year, horizon, archive))
        return [dict(policy=p) for p in study.original.POLICIES]

    monkeypatch.setattr(study.original, 'replay', fake)
    names = [r['policy'] for blend, width in study.SETTINGS
             for r in study.simulate((2026, blend, width))]
    assert calls == [(2026, 3, study.original.h.ROOT), (2026, 2, study.original.h.ROOT),
                     (2026, 3, study.ADAPTIVE)]
    assert names.count('dynamic') == 3
    assert len(names) == 14 and len(set(names)) == 12
    assert {'adaptive_equal_1', 'fixed_opening_2', 'fixed_consensus_3'} <= set(names)


def test_reject_unplanned_horizon():
    with pytest.raises(ValueError, match='horizon'):
        study.original.replay(2026, horizon=4)
