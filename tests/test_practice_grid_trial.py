import numpy as np
import pandas as pd

from scripts.practice_grid_trial import _qualifying_score, short_runs


def test_push_laps_require_comparable_peers_and_independent_stints():
    rows = []
    for driver, seconds in [('AAA', 80), ('BBB', 81), ('CCC', 82), ('DDD', 83)]:
        rows.append(dict(Driver=driver, Compound='SOFT', LapTimeSeconds=seconds,
                         LapStartTimeSeconds=500, Stint=1, TyreLife=2, IsAccurate=True,
                         Deleted=False, TrackStatus='1', PitOut=False, PitIn=False))
    rows.extend([{**rows[0], 'LapTimeSeconds': 79},
                 {**rows[0], 'LapTimeSeconds': 76, 'Stint': 2, 'TrackStatus': '2'},
                 {**rows[0], 'LapTimeSeconds': 75, 'Stint': 3, 'Deleted': True},
                 {**rows[0], 'LapTimeSeconds': 74, 'Stint': 4, 'Compound': 'HARD'},
                 {**rows[0], 'LapTimeSeconds': 73, 'Stint': 5, 'LapStartTimeSeconds': 1200}])
    evidence = short_runs(pd.DataFrame(rows)).set_index('Driver')
    assert evidence.loc['AAA', 'attempts'] == 1
    assert evidence.loc['AAA', 'peers'] == 3
    assert np.isclose(evidence.loc['AAA', 'gap'], (79 / 82 - 1) * 100)


def test_qualifying_metrics_refuse_a_different_roster():
    actual = {str(i): i + 1 for i in range(12)}
    prediction = {code: {'expected_position': rank, 'position_probability': vector.tolist()}
                  for (code, rank), vector in zip(actual.items(), np.eye(len(actual)))}
    assert _qualifying_score(prediction, actual) == {
        'rank_mae': 0, 'position_rps': 0, 'pole_brier': 0, 'q3_brier': 0}
    assert _qualifying_score(prediction, dict(list(actual.items())[1:])) is None
