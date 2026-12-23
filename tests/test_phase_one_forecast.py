import pandas as pd

from src.app_services.beta import forecast_config
from src.app_services.config_service import load_json_config
from src.fantasy import add_simulated_fantasy_points
from src.model_config import fantasy_scoring_for_season
from src.simulate import simulate_races
from src.sprint import simulate_sprints


def test_forecast_inherits_source_history_and_weather(tmp_path):
    cfg = forecast_config(dict(year=2026, event='Example', session='PRE'), tmp_path, 100, 42, .55)
    defaults = load_json_config()
    for key in ('n_baseline_races', 'historical_strategy_lookback_years'):
        assert cfg['run'][key] == defaults['run'][key]
    assert cfg['model']['use_weather_forecast'] == defaults['model']['use_weather_forecast']
    assert not cfg['outputs']['post_to_discord'] and cfg['ignore_environment_overrides']


def test_sprint_loss_limit_only_for_2026_sprint():
    rows = pd.DataFrame({'Driver': 'TEST', 'sprint_positions_gained': [-9,-10,-11,-15],
                         'sprint_position': [10,11,12,16], 'sprint_overtakes': 0,
                         'positions_gained': -15, 'finish_position': 16})
    scored = add_simulated_fantasy_points(rows)
    assert scored.sprint_fantasy_points.tolist() == [-9,-10,-10,-10]
    assert scored.position_change_points.eq(-15).all()
    assert add_simulated_fantasy_points(rows, fantasy_scoring_for_season(2025)).sprint_fantasy_points.iloc[-1] == -15
    assert add_simulated_fantasy_points(rows.assign(sprint_dnf=True)).sprint_fantasy_points.eq(-10).all()


def test_single_award_in_both_sessions_with_no_top_ten_cutoff():
    features = pd.DataFrame({'Driver': [f'D{i}' for i in range(22)], 'Team':'Test',
                             'grid_position':range(1,23), 'race_pace_score':.2,
                             'estimated_race_laps':56, 'performance_uncertainty':1.0})
    _, _, raw = simulate_races(features, n_sims=250, seed=17)
    sprint = simulate_sprints(features, 250, 17)
    assert raw.groupby('sim_id').fastest_lap.sum().eq(1).all()
    assert raw.loc[raw.fastest_lap,'finish_position'].gt(10).any()
    assert sprint.groupby('sim_id').sprint_fastest_lap.sum().eq(1).all()
    assert not sprint.loc[sprint.sprint_dnf,'sprint_fastest_lap'].any()
    pts = add_simulated_fantasy_points(sprint).sprint_fantasy_points
    control = add_simulated_fantasy_points(sprint.drop(columns='sprint_fastest_lap')).sprint_fantasy_points
    assert (pts-control).round(5).eq(sprint.sprint_fastest_lap*5).all()
