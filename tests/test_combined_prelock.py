from types import SimpleNamespace

import pandas as pd
import pytest

from scripts import combined_prelock as study


def race(n):
    results = pd.DataFrame(dict(Abbreviation=list('ABC'), Position=[3, 1, 2]))
    return SimpleNamespace(key=(2025, n), sessions={'Q': SimpleNamespace(results=results)})


def test_combined_preserves_risk_and_matches_grid(monkeypatch):
    frame = pd.DataFrame(dict(Driver=list('ABC'), grid_position=[1, 2, 3],
                              grid_source='estimated_model_grid'))
    risk = frame.assign(retirement_risk=[.04, .12, .08], retirement_distance=[.5, .4, .6])
    prior = [race(i) for i in range(1, 6)]
    grid = study.recent_grid(frame, prior, (2025, 6))
    original = dict(control=frame, recent_q=grid, retirement=risk)
    monkeypatch.setattr(study, 'practice_forecast', lambda *_: (original, {'weather': 'dry'}))
    arms, options = study.forecast(None, prior, {}, dict(year=2025, round=6))
    combined = arms['combined']
    assert combined.grid_position.tolist() == grid.grid_position.tolist() == [2, 1, 3]
    pd.testing.assert_frame_equal(combined.filter(regex='retirement'), risk.filter(regex='retirement'))
    assert risk.grid_position.tolist() == [1, 2, 3]
    assert options == {'weather': 'dry'}
    assert [study.classification(k) for k in arms] == ['legacy', 'legacy', 'completed_laps_v1', 'completed_laps_v1']
    with pytest.raises(ValueError):
        study.classification('wrong')


@pytest.mark.parametrize('keys', [[1, 2, 3], [2, 1], [1, 1]])
def test_future_duplicate_or_unsorted_history_rejected(keys):
    with pytest.raises(ValueError, match='chronological'):
        study.forecast(None, [race(i) for i in keys], {}, dict(year=2025, round=3))


def test_paired_replays_reject_missing_arms_and_drift():
    data = pd.DataFrame(dict(year=2025, round=1, seed=42, finish_mae=2., loss=2.1,
                             dnf_brier=.1, q_mae=3., pace_mae=3., win_brier=.05, podium_brier=.08,
                             arm=['control', 'recent_q', 'retirement', 'combined']))
    study.validate_pairing(data, data)
    with pytest.raises(ValueError, match='pairing'):
        study.validate_pairing(data.iloc[:-1], data)
    with pytest.raises(AssertionError):
        study.validate_pairing(data.assign(loss=3.), data)
