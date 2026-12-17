import pandas as pd
import pytest

from scripts.phase_two_prelock import robust_pace
from src.simulate import simulate_races


def test_sparse_historical_gap_shrinks_only_in_candidate():
    frame = pd.DataFrame(dict(Driver=['A','B'],race_pace_score=[12.,2.],
                              long_run_pace_score=[13.,3.],current_weight=[.5,.5]))
    history = pd.DataFrame(dict(Driver=['A','B'],Team='T',source_year=2026,source_round=1,
                                clean_laps=[2,40],relative_pace=[22.,2.]))
    result = robust_pace(frame,history)
    assert result.race_pace_score.tolist()==[4.,2.]
    assert result.long_run_pace_score.tolist()==[5.,3.]
    assert frame.race_pace_score.tolist()==[12.,2.]


def test_shared_qualifying_pace_changes_only_the_race_draw():
    features = pd.DataFrame(dict(Driver=list('ABCD'),Team='T',grid_position=[1,2,3,4],
                                 grid_source='estimated_model_grid',race_pace_score=.5,
                                 estimated_race_laps=52,performance_uncertainty=1.0))
    with pytest.raises(ValueError,match='sampled grid'):
        simulate_races(features,100,42,qualifying_race_link_seconds=.5)
    draws = [simulate_races(features,200,42,sample_estimated_grid=True,
                            qualifying_race_link_seconds=scale)[2] for scale in (0,.5)]
    for column in ['qualifying_position','grid_position','dnf']:
        assert draws[0][column].equals(draws[1][column])
    assert not draws[0].finish_position.equals(draws[1].finish_position)
