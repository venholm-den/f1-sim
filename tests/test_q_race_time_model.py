import json
import pandas as pd
import pytest

from src.model_config import Q_RACE_TIME_MODEL
from src.performance import add_performance_profile, configured_race_time_model
from src.simulate import simulate_races
from tests.test_simulate import _minimal_features


def test_recorded_profile_reproduces_audited_ablation_exactly():
    features = _minimal_features()
    features['tyre_deg_score'] = [.04, .01, .02, .03]
    features['long_run_pace_score'] += [.5, .1, .3, .8]
    expected = simulate_races(features, n_sims=500, seed=123,
                             parameter_overrides={'tyre_deg_multiplier': 0, 'long_run_penalty_multiplier': 0})
    features['race_time_model'] = Q_RACE_TIME_MODEL
    actual = simulate_races(features, n_sims=500, seed=123)
    for left, right in zip(expected, actual):
        pd.testing.assert_frame_equal(left, right.drop(columns='race_time_model', errors='ignore'))


@pytest.mark.parametrize('session', ['PRE', 'FP2', 'Q'])
def test_profile_only_applies_to_audited_stage(session):
    features = add_performance_profile(_minimal_features(), current_session_type=session,
                                      q_race_time_model=Q_RACE_TIME_MODEL)
    assert set(features.race_time_model) == {Q_RACE_TIME_MODEL if session == 'Q' else 'legacy'}


def test_legacy_workspace_config_preserved_and_bad_profiles_rejected(tmp_path):
    assert configured_race_time_model(tmp_path, 'Q') == 'legacy'
    (tmp_path/'config').mkdir()
    path = tmp_path/'config/default_run_config.json'
    path.write_text(json.dumps({'model': {'q_race_time_model': Q_RACE_TIME_MODEL}}))
    assert configured_race_time_model(tmp_path, 'Q') == Q_RACE_TIME_MODEL
    assert configured_race_time_model(tmp_path, 'FP2') == 'legacy'
    path.write_text(json.dumps({'model': {'q_race_time_model': 'typo'}}))
    with pytest.raises(ValueError, match='Unknown'):
        configured_race_time_model(tmp_path, 'Q')
    features = _minimal_features()
    features['race_time_model'] = [Q_RACE_TIME_MODEL, 'legacy', 'legacy', 'legacy']
    with pytest.raises(ValueError, match='uniform'):
        simulate_races(features, n_sims=100)
    features['race_time_model'] = Q_RACE_TIME_MODEL
    with pytest.raises(ValueError, match='contradicts'):
        simulate_races(features, n_sims=100, parameter_overrides={'tyre_deg_multiplier': 7})


def test_model_revision_is_frozen_once_and_previous_snapshot_is_untouched(tmp_path, monkeypatch):
    from src.app_services import forecast_automation as automation
    from tests.test_forecast_automation import sample_context, fake_forecast
    context = {**sample_context('Q'), 'race_start_utc': '2099-06-07T14:00:00+00:00'}
    monkeypatch.setattr(automation, 'next_race', lambda root: context)
    monkeypatch.setattr(automation, 'run_forecast', fake_forecast)
    first = automation.run_automated_forecast(tmp_path, n_sims=100)
    from pathlib import Path
    previous = Path(first['folder'])
    frozen = {path.name: path.read_bytes() for path in (previous/'frozen').iterdir() if path.is_file()}
    (tmp_path/'config').mkdir()
    (tmp_path/'config/default_run_config.json').write_text(json.dumps({'model': {'q_race_time_model': Q_RACE_TIME_MODEL}}))

    def new_forecast(folder, job, context=None):
        from src.app_services.beta import freeze_snapshot
        (folder/'forecast_context.json').write_text(json.dumps(context))
        pd.DataFrame({'Driver': ['A'], 'avg_finish': [1.0]}).to_csv(folder/'simulation_summary.csv', index=False)
        pd.DataFrame({'Driver': ['A'], 'race_time_model': [Q_RACE_TIME_MODEL]}).to_csv(folder/'features.csv', index=False)
        freeze_snapshot(folder, context, now='2026-06-05T16:01:00Z')

    monkeypatch.setattr(automation, 'run_forecast', new_forecast)
    second = automation.run_automated_forecast(tmp_path, n_sims=100)
    third = automation.run_automated_forecast(tmp_path, n_sims=100)
    assert second['context']['revision_reason'] == 'model_update'
    assert second['context']['supersedes_forecast'] == previous.name
    assert third['status'] == 'skipped'
    assert third['folder'] == second['folder']
    assert frozen == {path.name: path.read_bytes() for path in (previous/'frozen').iterdir() if path.is_file()}
    from src.app_services.discord_reports import forecast_message
    message = forecast_message(Path(second['folder']))['embeds'][0]
    assert 'model update' in message['title']
    assert 'time losses disabled' in message['fields'][0]['value']


def test_profile_config_round_trip(tmp_path):
    from src.run_config import load_app_config, config_to_dict
    path = tmp_path/'config.json'
    path.write_text(json.dumps({'model': {'q_race_time_model': Q_RACE_TIME_MODEL}}))
    assert config_to_dict(load_app_config(path))['model']['q_race_time_model'] == Q_RACE_TIME_MODEL
