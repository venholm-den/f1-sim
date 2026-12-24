"""Everything the Circuit Radar overview needs that the saved run does not carry.

* The circuit outline: the downloaded archive first (``archive_telemetry.layout``),
  then the bundled open outline in ``data/circuit_outlines`` (MIT, see LICENSE.md).
* Where places change hands: ``track_hotspots``, cached per archive state.
* How much each session moved the forecast: win chances from the frozen
  forecast after each session, compared with the one before.
* The circuit's profile numbers from ``data/track_profiles.csv``.

Display only. Nothing here changes a forecast input.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import pandas as pd

from src.app_services import track_hotspots
from src.app_services.forecast_automation import find_frozen_forecast

OUTLINE_DIR = Path(__file__).resolve().parents[2] / 'data' / 'circuit_outlines'
SESSIONS = ('PRE', 'FP1', 'FP2', 'FP3', 'SQ', 'S', 'Q')
OUTLINE_POINTS = 450


def bundled_outline(circuit_id, outline_dir=OUTLINE_DIR):
    """Outline points from the bundled open dataset, in metres, y up like FastF1."""
    try:
        ids = json.loads((outline_dir / 'circuit_ids.json').read_text(encoding='utf-8'))
        features = json.loads((outline_dir / 'f1-circuits.geojson').read_text(encoding='utf-8'))['features']
    except (OSError, ValueError, KeyError):
        return []
    feature_id = ids.get(str(circuit_id or ''))
    feature = next((f for f in features if f.get('properties', {}).get('id') == feature_id), None)
    if not feature or feature.get('geometry', {}).get('type') != 'LineString':
        return []
    coordinates = feature['geometry']['coordinates']
    lat0 = sum(c[1] for c in coordinates) / len(coordinates)
    scale = math.cos(math.radians(lat0)) * 111320.0
    points = [{'x': (c[0] - coordinates[0][0]) * scale, 'y': (c[1] - coordinates[0][1]) * 111320.0}
              for c in coordinates]
    if len(points) > OUTLINE_POINTS:
        step = len(points) / OUTLINE_POINTS
        points = [points[int(i * step)] for i in range(OUTLINE_POINTS)]
    return points


def _archive_signature(root, event):
    archive = Path(root) / 'data' / 'historical_library'
    try:
        from src.app_services import historical_library as library
        archive = library.library_root(root)
    except Exception:  # noqa: BLE001 - a missing archive simply has no signature
        pass
    parts = sorted(str(p.relative_to(archive)) + str(p.stat().st_mtime_ns)
                   for p in archive.glob('[0-9][0-9][0-9][0-9]/detailed/*/session.json'))
    return hashlib.sha256((track_hotspots.VERSION + event + '|'.join(parts)).encode()).hexdigest()[:16]


def cached_hotspots(root, year, event, points, venue=None, outline_source='archive', quick=False):
    """Hotspots for this circuit, recomputed only when the archive changes.

    Reading several races takes many seconds, so ``quick`` returns the cache or
    a ``pending`` result with no cells, and the caller asks again for the rest.
    """
    cache = Path(root) / 'outputs' / 'radar_cache'
    key = f"{int(year)}_{''.join(ch if ch.isalnum() else '_' for ch in event)}"
    signature = _archive_signature(root, event) + outline_source
    path = cache / f'{key}.json'
    try:
        saved = json.loads(path.read_text(encoding='utf-8'))
        if saved.get('signature') == signature:
            return saved['result']
    except (OSError, ValueError, KeyError):
        pass
    if outline_source != 'archive':
        # Pass locations are fractions of the archived lap; they only line up
        # with an archive outline, so a bundled outline uses straights instead.
        return {'version': track_hotspots.VERSION, 'source': 'geometry', 'races': [], 'passes': 0,
                'hotspots': track_hotspots.geometry_hotspots(points),
                'message': 'Bundled outline in use, so cells sit at the ends of the longest straights.'}
    if quick:
        return {'source': 'pending', 'pending': True, 'races': [], 'passes': 0, 'hotspots': [],
                'message': 'Reading archived races to find where places change hands…'}
    result = track_hotspots.circuit_hotspots(root, year, event, points, venue)
    try:
        cache.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({'signature': signature, 'result': result}), encoding='utf-8')
    except OSError:
        pass
    return result


def session_movement(root, year, event):
    """Win-chance swing after each session that has a frozen forecast."""
    previous, rows = None, []
    for session in SESSIONS:
        folder = find_frozen_forecast(root, {'year': int(year), 'event': event, 'session': session})
        if not folder:
            continue
        try:
            summary = pd.read_csv(Path(folder) / 'frozen' / 'simulation_summary.csv')
        except (OSError, ValueError):
            continue
        if not {'Driver', 'win_chance'}.issubset(summary):
            continue
        win = dict(zip(summary.Driver.astype(str), pd.to_numeric(summary.win_chance, errors='coerce').fillna(0)))
        row = {'session': session, 'folder': Path(folder).name, 'swing': None, 'movers': []}
        if previous is not None:
            drivers = set(win) | set(previous)
            delta = {d: win.get(d, 0) - previous.get(d, 0) for d in drivers}
            row['swing'] = round(sum(abs(v) for v in delta.values()) * 50, 1)  # points of win chance moved
            row['movers'] = [{'driver': d, 'delta': round(v * 100, 1)}
                             for d, v in sorted(delta.items(), key=lambda kv: -abs(kv[1]))[:3] if abs(v) >= .005]
        rows.append(row)
        previous = win
    return rows


def _profile_row(circuit_id, path=OUTLINE_DIR.parent / 'track_profiles.csv'):
    try:
        frame = pd.read_csv(path)
    except (OSError, ValueError):
        return {}
    rows = frame[frame.get('CircuitId', pd.Series(dtype=str)).astype(str) == str(circuit_id)]
    if rows.empty:
        return {}
    row = rows.sort_values('LastSeason', ascending=False).iloc[0] if 'LastSeason' in rows else rows.iloc[0]
    out = {}
    for key in ('CircuitLengthKm', 'RaceLaps'):
        value = pd.to_numeric(row.get(key), errors='coerce')
        out[key] = None if pd.isna(value) else float(value)
    return out


def weekend_radar(root, year, event, layout, profile, quick=False):
    """One payload for the overview: outline, hotspots, movement and profile."""
    points = layout.get('points') or []
    source = 'archive'
    note = layout.get('message', '')
    if not points:
        points = bundled_outline(profile.get('circuit_id'))
        source = 'bundled' if points else 'none'
        note = ('Outline from the open f1-circuits dataset (MIT, github.com/bacinger/f1-circuits); '
                'download this circuit with telemetry for the measured outline.') if points else note
    venue = {'circuit_id': profile.get('circuit_id'), 'layout_id': profile.get('layout_id')}
    hotspots = cached_hotspots(root, year, event, points, venue, source, quick) if points else {'hotspots': [], 'source': 'none'}

    def number(value):
        value = pd.to_numeric(value, errors='coerce')
        return None if value is None or pd.isna(value) else float(value)

    length = number(profile.get('lap_length_metres'))
    if not length:
        length = (_profile_row(profile.get('circuit_id')).get('CircuitLengthKm') or 0) * 1000 or None
    laps = number(profile.get('race_laps')) or _profile_row(profile.get('circuit_id')).get('RaceLaps')
    return {
        'year': int(year), 'event': event,
        'outline': [{'x': p['x'], 'y': p['y']} for p in points], 'outlineSource': source, 'outlineNote': note,
        'sectors': layout.get('sectors', {}), 'fastestLap': layout.get('fastestLap', {}),
        'hotspots': hotspots,
        'movement': session_movement(root, year, event),
        'profile': {'circuit': profile.get('circuit_name') or event, 'country': profile.get('venue_country'),
                    'safetyCar': number(profile.get('safety_car_chance')),
                    'overtaking': number(profile.get('overtaking_difficulty')),
                    'redFlag': number(profile.get('red_flag_base_chance')), 'laps': laps,
                    'lengthKm': length / 1000 if length else None, 'status': profile.get('profile_status'),
                    'notes': profile.get('notes', '')},
    }
