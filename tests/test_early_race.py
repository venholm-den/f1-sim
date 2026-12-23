import numpy as np
import pandas as pd
import pytest

from scripts.early_race import estimate_grid, practice_pace, replay


def stage(rnd, session):
    pos = np.arange(1, 21)
    return pd.DataFrame(dict(year=2025, round=rnd, session=session, Driver=pos, arm='established',
                             split='previously_seen_diagnostic', avg_finish=pos, podium_chance=.15,
                             dnf_chance=.1, actual_position=pos[::-1], actual_dnf=0.))


def test_cutoff_and_practice_restrictions():
    sim = stage(1, 'PRE').set_index('Driver')
    with pytest.raises(ValueError, match='cutoff'):
        estimate_grid((2025,1), 'PRE', sim, {(2025,1):sim.avg_finish}, None)
    with pytest.raises(ValueError, match='cannot enter'):
        estimate_grid((2025,1), 'PRE', sim, {}, sim.avg_finish)


def test_clean_practice_pace_and_missing_driver():
    laps = pd.DataFrame(dict(Driver=[1]*5+[2], CleanPushLap=[True]*4+[False,True],
                             LapTimeSeconds=[20, 90, 99, 101, 60, 80]))
    pace = practice_pace(laps)
    assert pace[1] == 90
    sim = stage(1, 'FP2').set_index('Driver')
    grid = estimate_grid((2025,1), 'FP2', sim, {}, pace)
    assert grid[1] > grid[2]
    assert grid[3] == 3


def test_predictions_do_not_depend_on_target_outcomes_or_target_qualifying():
    data = pd.concat([stage(1, 'Q'), stage(2, 'FP2'), stage(2, 'PRE'), stage(2, 'Q')])
    target = (2025,2)
    positions = pd.Series(range(1,21), index=range(1,21))
    _, predictions = replay(data, {target:positions}, {target:positions})
    data.loc[data['round'] == 2, 'actual_position'] = data.loc[data['round'] == 2, 'Driver']
    _, changed = replay(data, {target:21-positions}, {target:positions})
    pd.testing.assert_frame_equal(predictions, changed)
    assert predictions[predictions.session == 'PRE'].practice_seconds.isna().all()
    np.testing.assert_allclose(predictions.groupby('session').podium_chance.sum(), 3)
