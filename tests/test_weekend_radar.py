from pathlib import Path

import pandas as pd

from src.app_services import weekend_radar


def test_bundled_outline_covers_mapped_circuits():
    points = weekend_radar.bundled_outline('albert_park')
    assert 50 <= len(points) <= 450
    xs = [p['x'] for p in points]
    assert max(xs) - min(xs) > 500  # metres, not degrees
    assert weekend_radar.bundled_outline('not_a_circuit') == []


def test_radar_falls_back_to_bundled_outline_and_geometry(tmp_path):
    profile = {'circuit_id': 'monaco', 'circuit_name': 'Circuit de Monaco', 'safety_car_chance': .6,
               'overtaking_difficulty': .95}
    payload = weekend_radar.weekend_radar(tmp_path, 2027, 'Monaco Grand Prix', {'points': []}, profile)
    assert payload['outlineSource'] == 'bundled'
    assert 'bacinger' in payload['outlineNote']
    assert payload['hotspots']['source'] == 'geometry'
    assert payload['hotspots']['hotspots']
    assert payload['profile']['safetyCar'] == .6
    assert payload['movement'] == []


def test_session_movement_measures_win_chance_swing(tmp_path, monkeypatch):
    folders = {}
    for session, wins in (('FP1', [.5, .3, .2]), ('FP2', [.4, .4, .2])):
        folder = tmp_path / session
        (folder / 'frozen').mkdir(parents=True)
        pd.DataFrame({'Driver': ['NOR', 'VER', 'PIA'], 'win_chance': wins}).to_csv(
            folder / 'frozen' / 'simulation_summary.csv', index=False)
        folders[session] = folder
    monkeypatch.setattr(weekend_radar, 'find_frozen_forecast', lambda root, key: folders.get(key['session']))
    rows = weekend_radar.session_movement(tmp_path, 2027, 'Australian Grand Prix')
    assert [r['session'] for r in rows] == ['FP1', 'FP2']
    assert rows[0]['swing'] is None
    assert rows[1]['swing'] == 10.0
    assert {m['driver'] for m in rows[1]['movers']} == {'NOR', 'VER'}
