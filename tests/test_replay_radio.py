from unittest.mock import Mock

import pandas as pd
import pytest

from src.app_services import replay_radio as radio


def test_clip_bounds_session_and_source():
    origin = pd.Timestamp('2025-09-07T12:00:00Z')
    clip = {'session_key': 42, 'driver_number': 4, 'date': '2025-09-07T13:00:05.250Z',
            'recording_url': 'https://livetiming.formula1.com/static/2025/test.mp3'}
    rows = [clip, dict(clip, session_key=99), dict(clip, driver_number=44), dict(clip, date=None),
            dict(clip, date='2025-09-07T12:01:00Z'), dict(clip, recording_url='https://example.org/static/a.mp3')]
    assert radio._clips(rows, origin, 3600, 3700, {'4'}, 42) == [
        {'t': 3605.25, 'number': '4', 'url': clip['recording_url']}]


def test_radio_matches_session_by_absolute_time(monkeypatch):
    tables = {
        'laps': pd.DataFrame([dict(DriverNumber=4, LapNumber=1, LapStartTimeSeconds=3600, LapTimeSeconds=90)]),
        'car_4': pd.DataFrame([dict(Date='2025-09-07 12:03:00.000', SessionTime='0 days 00:03:00')]),
    }
    monkeypatch.setattr(radio.replay, '_open', lambda *_: ({'session': 'R', 'year': 2025}, tables))
    monkeypatch.setattr(radio.replay, '_read', lambda files, table: files[table])
    client = Mock()
    monkeypatch.setattr(radio, 'OpenF1Client', lambda **_: client)
    match = dict(session_name='Race', date_start='2025-09-07T15:00:00+02:00', session_key=42)
    client.get_json.side_effect = [[match, dict(match, date_start='2025-09-14T13:00:00Z')], []]
    assert radio.recordings(None, 'race') == []
    client.get_json.assert_called_with('team_radio', {'session_key': 42})
    client.get_json.side_effect = [[match, match]]
    with pytest.raises(ValueError, match='unique'):
        radio.recordings(None, 'race')
