import pandas as pd

from src.practice_grid_blend import (apply_blended_grid, apply_prelock_grid, one_lap_gaps,
                                     practice_from_lap_details, qualifying_score)

DRIVERS = [f'D{i:02d}' for i in range(12)]
TEAMS = {d: f'T{i // 2}' for i, d in enumerate(DRIVERS)}


def laps(order, session='FP3', deleted=None):
    rows = []
    for rank, driver in enumerate(order):
        rows.append(dict(Session=session, Driver=driver, Team=TEAMS[driver], LapTimeSeconds=90 + rank * 0.1,
                         Deleted=driver == deleted, PitOut=False, PitIn=False))
        rows.append(dict(Session=session, Driver=driver, Team=TEAMS[driver], LapTimeSeconds=95.0,
                         Deleted=False, PitOut=False, PitIn=False))
    return pd.DataFrame(rows)


def features():
    return pd.DataFrame({'Driver': DRIVERS, 'Team': [TEAMS[d] for d in DRIVERS],
                         'grid_position': range(len(DRIVERS), 0, -1),
                         'estimated_grid_position': range(len(DRIVERS), 0, -1),
                         'grid_source': 'estimated_model_grid'})


def test_one_lap_gaps_use_best_valid_lap_and_ignore_deleted_laps():
    gaps = one_lap_gaps(laps(DRIVERS, deleted='D00'))
    assert gaps.idxmin() == 'D01'
    assert gaps['D00'] > gaps['D01']  # only the slow undeleted lap counts


def test_practice_and_prior_qualifying_are_weighted_together():
    fp3 = laps(DRIVERS)
    prior = [(pd.Series({d: i * 0.1 for i, d in enumerate(reversed(DRIVERS))}), pd.Series(TEAMS))]
    practice_only = qualifying_score(DRIVERS, TEAMS, {'FP3': fp3}, [])
    blended = qualifying_score(DRIVERS, TEAMS, {'FP3': fp3}, prior)
    assert practice_only.idxmin() == 'D00'
    # Equal FP3 and prior weights pull the two ends towards each other.
    assert blended['D00'] > practice_only['D00'] and blended['D11'] < practice_only['D11']


def test_blended_grid_reranks_only_an_estimated_grid():
    frame = features()
    score = pd.Series({d: i for i, d in enumerate(DRIVERS)})
    grid = apply_blended_grid(frame, score)
    assert grid.set_index('Driver').grid_position.to_dict() == {d: i + 1 for i, d in enumerate(DRIVERS)}
    frame['grid_source'] = 'actual_qualifying'
    blended, provenance = apply_prelock_grid(frame, {'FP3': laps(DRIVERS)}, [])
    assert not provenance['applied'] and blended is frame


def test_drivers_without_evidence_go_to_the_back_in_their_old_order():
    score = pd.Series({d: i for i, d in enumerate(DRIVERS[:10])})
    grid = apply_blended_grid(features(), score).set_index('Driver').grid_position
    assert grid['D11'] == 11 and grid['D10'] == 12


def test_lap_details_split_into_practice_sessions():
    all_laps = pd.concat([laps(DRIVERS, 'FP1'), laps(DRIVERS, 'FP2'), laps(DRIVERS, 'Q')])
    assert sorted(practice_from_lap_details(all_laps)) == ['FP1', 'FP2']
    blended, provenance = apply_prelock_grid(features(), practice_from_lap_details(all_laps), [])
    assert provenance['applied'] and blended.set_index('Driver').grid_position['D00'] == 1


def test_run_config_accepts_the_candidate_and_rejects_unknown_values():
    import pytest
    from functools import partial
    from src.run_config import ModelSettings
    settings = partial(ModelSettings, model_version='test', use_fastf1_weather=False,
                       use_race_control_context=False, use_track_red_flag_base_chance=False)
    assert settings(prelock_grid_model='practice_blend_v1').prelock_grid_model == 'practice_blend_v1'
    with pytest.raises(ValueError):
        settings(prelock_grid_model='other')



def test_lap_details_never_use_sessions_after_the_forecast_session():
    all_laps = pd.concat([laps(DRIVERS, s) for s in ('FP1', 'FP2', 'FP3', 'SQ')])
    assert sorted(practice_from_lap_details(all_laps, 'FP2')) == ['FP1', 'FP2']
    assert sorted(practice_from_lap_details(all_laps, 'FP1')) == ['FP1']
    assert sorted(practice_from_lap_details(all_laps, 'FP1', include_sq=True)) == ['FP1', 'SQ']
    assert sorted(practice_from_lap_details(all_laps, 'FP3')) == ['FP1', 'FP2', 'FP3']
