from types import SimpleNamespace

import pandas as pd
import pytest

from scripts.prelock_archive import pace_error, quali_error, recent_grid


def grid():
    return pd.DataFrame(dict(Driver=list('ABC'), grid_position=[1,2,3],
                             grid_source='estimated_model_grid'), index=[5,3,9])


def qualifying():
    return SimpleNamespace(results=pd.DataFrame(dict(Abbreviation=list('BCA'),Position=[1,2,3])))


def test_recent_grid_shrinks_and_preserves_alignment():
    frame = grid()
    races = [SimpleNamespace(key=(2024,i),sessions={'Q':qualifying()}) for i in range(1,6)]
    assert recent_grid(frame,races[:1],(2024,6)).grid_position.tolist() == [1,2,3]
    updated = recent_grid(frame,races,(2024,6))
    assert updated.grid_position.tolist() == [2,1,3]
    assert frame.grid_position.tolist() == [1,2,3]
    assert quali_error(updated,qualifying()) == pytest.approx(2/3)


def test_grid_rejects_duplicates_target_and_actual_order():
    race = SimpleNamespace(key=(2024,6),sessions={'Q':qualifying()})
    for prior in ([race],[race,race]):
        with pytest.raises(ValueError,match='earlier'):
            recent_grid(grid(),prior,(2024,6 if len(prior)==1 else 7))
    with pytest.raises(ValueError,match='Practice'):
        recent_grid(grid().assign(grid_source='actual_session_results'),[],(2024,6))


def test_quali_no_imputation():
    q = qualifying()
    assert quali_error(grid(),None) is None
    q.results.loc[0,'Position'] = 2
    assert quali_error(grid(),q) is None
    q.results = q.results.iloc[1:]
    assert quali_error(grid(),q) is None


def test_pace_scores_matched_drivers_only():
    frame = pd.DataFrame(dict(Driver=list('ABCDEFGHIJK'),race_pace_score=range(11)))
    observed = frame.assign(relative_pace=[100]+list(range(10)),clean_laps=[1]+[6]*10)
    assert pace_error(frame,observed)==0
    assert pace_error(frame,observed.iloc[:-1]) is None


def test_paired_intervals_match_weekends():
    from scripts.prelock_intervals import paired_intervals
    events = pd.DataFrame(dict(timing='timed',format='Sprint',year=2025,round=[1,2,1,2],
                               arm=['control','control','trial','trial'],q_mae=[2,3,1,2],
                               pace_mae=0,finish_mae=0,loss=0,dnf_brier=0,win_brier=0,podium_brier=0))
    row = paired_intervals(events).iloc[0]
    assert row.low == row.high == row.delta == -1
    with pytest.raises(ValueError,match='Unmatched'):
        paired_intervals(events.iloc[:-1])
