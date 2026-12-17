"""Optional OpenF1 radio lookup. Local replay never depends on network access."""
from urllib.parse import urlsplit

import pandas as pd
import requests

from src.data_sources.openf1 import OpenF1Client
from . import session_replay as replay

_NAMES = {'R': 'Race', 'Q': 'Qualifying', 'S': 'Sprint', 'SQ': 'Sprint Qualifying',
          'SS': 'Sprint Shootout', 'FP1': 'Practice 1', 'FP2': 'Practice 2', 'FP3': 'Practice 3'}


def _utc(value):
    return pd.to_datetime(value, errors='coerce', utc=True)


def _origin(files):
    for table in files:
        if not table.startswith(('position_', 'car_')):
            continue
        frame = replay._read(files, table)
        if {'Date', 'SessionTime'}.issubset(frame):
            origins = _utc(frame.Date) - pd.to_timedelta(frame.SessionTime, errors='coerce')
            if origins.notna().any():
                return origins.median()
    raise ValueError('No UTC time reference in this archive.')


def _clips(rows, origin, start, end, numbers, key):
    clips = []
    for row in rows:
        driver = replay._number(row.get('driver_number'))
        if driver not in numbers or row.get('session_key') != key:
            continue
        stamp = _utc(row.get('date'))
        if pd.isna(stamp):
            continue
        t = (stamp-origin).total_seconds()
        url = str(row.get('recording_url', ''))
        parsed = urlsplit(url)
        if (start <= t <= end and parsed.scheme == 'https' and parsed.netloc == 'livetiming.formula1.com'
                and parsed.path.startswith('/static/') and parsed.path.lower().endswith('.mp3')):
            clips.append({'t': t, 'number': driver, 'url': url})
    return sorted(clips, key=lambda clip: clip['t'])


def recordings(root, session_id):
    saved, files = replay._open(root, session_id)
    name = _NAMES.get(saved['session'])
    if not name or saved['year'] < 2023:
        raise ValueError('OpenF1 radio requires a supported session from 2023 onwards.')
    _, laps = replay._drivers_and_laps(replay._read(files, 'laps'))
    rows = [lap for group in laps.values() for lap in group]
    start = min(lap['start'] for lap in rows if lap['start'] is not None)
    end = max(lap['end'] for lap in rows if lap['end'] is not None)
    origin = _origin(files)
    first = origin + pd.Timedelta(seconds=start)
    client = OpenF1Client(timeout_seconds=10)
    try:
        sessions = client.get_json('sessions', {'year': saved['year'], 'session_name': name})
        matches = [s for s in sessions if s.get('session_name') == name
                   and abs(_utc(s['date_start'])-first) < pd.Timedelta(hours=3)]
        if len(matches) != 1:
            raise ValueError('No unique OpenF1 session matches the archived start time.')
        key = int(matches[0]['session_key'])
        radio = client.get_json('team_radio', {'session_key': key})
    except requests.RequestException as error:
        raise ValueError('OpenF1 is unavailable. Try again later.') from error
    return _clips(radio, origin, start, end, laps, key)
