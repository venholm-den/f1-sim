"""Where on a circuit places change hands, measured from archived race telemetry.

The race simulator works lap by lap and has no idea where on the track a pass
happens. This module looks at past races at the same circuit in the downloaded
archive instead: every car's position samples are projected onto the circuit
outline, turned into race distance, and an on-track pass is recorded wherever
two cars on the same lap swap order. Passes are excluded when either car is on
a pit in/out lap, when the track is not green (safety car, VSC, red flag) and
when a car has no position sample nearby, so pit stops and lapping are not
counted. Lap 1 is kept and reported separately, because it is where many races
are decided.

When the archive has no usable race at the circuit, ``geometry_hotspots``
places the cells at the ends of the longest straights of the outline instead
and says so. Either way the result is a display aid only: forecast inputs are
unchanged.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from src.app_services import historical_library as library
from src.app_services.archive_telemetry import _position_samples, _seconds, MAX_FROZEN_SHARE, frozen_share
from src.venues import canonical_venue

VERSION = 'track_hotspots_v5'
GRID_STEP_SECONDS = 1.0
MAX_SAMPLE_GAP_SECONDS = 3.0
SAME_LAP_GAP = 0.05  # laps; larger gaps are lapping, not racing
HOLD_STEPS = 5  # a new order must last this many grid steps, so sample noise is not a pass
BINS = 200
SMOOTH_SIGMA_BINS = 3.0
PEAK_SEPARATION = 0.08  # fraction of a lap between two reported hotspots
PEAK_HALF_WIDTH = 0.04
TOP = 3
MAX_OUTLINE_OFFSET = 0.005  # laps; cars further off the outline mean the race uses shifted coordinates


def _outline_xy(points):
    xy = np.array([(p['x'], p['y']) for p in points], dtype=float)
    if len(xy) < 20 or not np.isfinite(xy).all():
        raise ValueError('The circuit outline needs at least 20 finite points.')
    return xy


def _project(outline, xy):
    """Fraction of a lap (0-1) of the nearest outline point for each sample."""
    segment = np.r_[0, np.cumsum(np.linalg.norm(np.diff(outline, axis=0), axis=1))]
    total = segment[-1] + float(np.linalg.norm(outline[0] - outline[-1]))
    progress = segment / total
    nearest = np.empty(len(xy), dtype=int)
    for start in range(0, len(xy), 4096):
        chunk = xy[start:start + 4096]
        distance = ((chunk[:, None, :] - outline[None, :, :]) ** 2).sum(axis=2)
        nearest[start:start + 4096] = distance.argmin(axis=1)
    return progress[nearest]


def _race_distance(seconds, fraction, laps):
    """Unwrap lap fractions into race distance using each lap's start time."""
    laps = laps.sort_values('LapStartTimeSeconds')
    starts = laps.LapStartTimeSeconds.to_numpy(dtype=float)
    numbers = laps.LapNumber.to_numpy(dtype=float)
    index = np.searchsorted(starts, seconds, side='right') - 1
    valid = index >= 0
    lap = np.where(valid, numbers[np.clip(index, 0, None)], np.nan)
    distance = lap - 1 + fraction
    # Just after the line the projection can still say "end of the last lap".
    early = valid & (fraction > .85) & ((seconds - starts[np.clip(index, 0, None)]) < 10)
    distance = np.where(early, distance - 1, distance)
    return np.where(valid, distance, np.nan)


def _green(track_status, grid):
    """True where the track was green (status 1 or 2) at each grid time."""
    if track_status is None or track_status.empty or 'Time' not in track_status:
        return np.ones(len(grid), dtype=bool)
    frame = track_status.assign(t=_seconds(track_status.Time),
                                s=pd.to_numeric(track_status.get('Status'), errors='coerce'))
    frame = frame.dropna(subset=['t', 's']).sort_values('t')
    if frame.empty:
        return np.ones(len(grid), dtype=bool)
    index = np.searchsorted(frame.t.to_numpy(), grid, side='right') - 1
    status = np.where(index >= 0, frame.s.to_numpy()[np.clip(index, 0, None)], 1)
    return np.isin(status, (1, 2))


def race_passes(points, laps, positions, track_status=None):
    """On-track passes in one race as dicts with lap fraction and lap number.

    ``laps`` is the archived laps table, ``positions`` maps driver number to its
    archived position table and ``points`` is a circuit outline as returned by
    ``archive_telemetry.layout``.
    """
    outline = _outline_xy(points)
    required = {'DriverNumber', 'LapNumber', 'LapStartTimeSeconds'}
    if not required.issubset(laps):
        return []
    laps = laps.copy()
    for column in ('LapNumber', 'LapStartTimeSeconds', 'LapTimeSeconds'):
        if column in laps:
            laps[column] = pd.to_numeric(laps[column], errors='coerce')
    laps = laps.dropna(subset=['DriverNumber', 'LapNumber', 'LapStartTimeSeconds'])
    laps['number'] = laps.DriverNumber.map(lambda v: str(int(float(v))))
    if laps.empty:
        return []
    start = float(laps.LapStartTimeSeconds.min())
    end = float((laps.LapStartTimeSeconds + laps.get('LapTimeSeconds', 0).fillna(0)).max())
    grid = np.arange(start, end, GRID_STEP_SECONDS)
    if len(grid) < 2:
        return []
    numbers, rows, pit_rows = [], [], []
    for number, own in laps.groupby('number'):
        samples = _position_samples(positions.get(number, pd.DataFrame()))
        if 'Status' in samples:
            samples = samples[samples.Status.astype(str).str.lower().eq('ontrack')]
        samples = samples[~(samples.X.eq(0) & samples.Y.eq(0))] if not samples.empty else samples
        if len(samples) < 20:
            continue
        seconds = samples.seconds.to_numpy(dtype=float)
        fraction = _project(outline, samples[['X', 'Y']].to_numpy(dtype=float))
        distance = _race_distance(seconds, fraction, own)
        keep = np.isfinite(distance)
        seconds, distance = seconds[keep], distance[keep]
        if len(seconds) < 20:
            continue
        on_grid = np.interp(grid, seconds, distance)
        index = np.clip(np.searchsorted(seconds, grid), 1, len(seconds) - 1)
        gap = seconds[index] - seconds[index - 1]
        on_grid[(grid < seconds[0]) | (grid > seconds[-1]) | (gap > MAX_SAMPLE_GAP_SECONDS)] = np.nan
        pit = np.zeros(len(grid), dtype=bool)
        for column in ('PitIn', 'PitOut'):
            if column in own:
                flagged = own[own[column].astype(str).str.lower().isin(['true', '1'])]
                for _, lap in flagged.iterrows():
                    length = lap.get('LapTimeSeconds')
                    length = float(length) if pd.notna(length) and length > 0 else 120.0
                    pit |= (grid >= lap.LapStartTimeSeconds) & (grid <= lap.LapStartTimeSeconds + length)
        numbers.append(number)
        rows.append(on_grid)
        pit_rows.append(pit)
    if len(rows) < 2:
        return []
    distance = np.vstack(rows)
    blocked = np.vstack(pit_rows) | ~np.isfinite(distance) | ~_green(track_status, grid)[None, :]
    passes = []
    for a in range(len(rows)):
        for b in range(a + 1, len(rows)):
            diff = distance[a] - distance[b]
            ok = ~(blocked[a] | blocked[b]) & (np.abs(diff) < SAME_LAP_GAP)
            behind = diff < 0
            for i in np.flatnonzero(behind[:-1] != behind[1:]):
                before, after = slice(max(0, i - HOLD_STEPS + 1), i + 1), slice(i + 1, i + 1 + HOLD_STEPS)
                if (i + 1 < HOLD_STEPS or i + HOLD_STEPS >= len(diff)
                        or not ok[before].all() or not ok[after].all()
                        or not (behind[before] == behind[i]).all() or not (behind[after] == behind[i + 1]).all()):
                    continue
                where = float(((distance[a, i + 1] + distance[b, i + 1]) / 2) % 1.0)
                lap = int(math.floor(max(distance[a, i + 1], distance[b, i + 1]))) + 1
                passes.append({'fraction': where, 'lap': lap})
    return passes


def hotspots_from_passes(passes, top=TOP):
    """Smooth pass locations around the lap and report the strongest cells.

    A pass may carry a ``weight``; shares use it, so each race can count equally.
    """
    if not passes:
        return []
    weights = np.array([p.get('weight', 1.0) for p in passes], dtype=float)
    fractions = np.array([p['fraction'] for p in passes]) % 1.0
    counts = np.bincount((fractions * BINS).astype(int) % BINS, weights=weights, minlength=BINS)
    offsets = np.arange(-int(4 * SMOOTH_SIGMA_BINS), int(4 * SMOOTH_SIGMA_BINS) + 1)
    kernel = np.exp(-.5 * (offsets / SMOOTH_SIGMA_BINS) ** 2)
    kernel /= kernel.sum()
    smooth = np.zeros(BINS)
    for offset, weight in zip(offsets, kernel):
        smooth += weight * np.roll(counts, offset)
    total = weights.sum()
    laps = np.array([p.get('lap', 0) for p in passes])
    found, order = [], np.argsort(-smooth)
    for index in order:
        centre = (index + .5) / BINS
        if any(min(abs(centre - f['fraction']), 1 - abs(centre - f['fraction'])) < PEAK_SEPARATION for f in found):
            continue
        near = np.minimum(np.abs(fractions - centre), 1 - np.abs(fractions - centre)) <= PEAK_HALF_WIDTH
        if not near.any():
            break
        found.append({'fraction': round(float(centre), 4), 'share': round(float(weights[near].sum() / total), 3),
                      'passes': int(near.sum()), 'lapOneShare': round(float(weights[near][laps[near] == 1].sum() / weights[near].sum()), 3)})
        if len(found) == top:
            break
    return sorted(found, key=lambda spot: -spot['share'])


def geometry_hotspots(points, top=TOP):
    """Fallback cells at the ends of the longest straights of an outline."""
    outline = _outline_xy(points)
    closed = np.vstack([outline, outline[:1]])
    lengths = np.linalg.norm(np.diff(closed, axis=0), axis=1)
    cumulative = np.r_[0, np.cumsum(lengths)]
    total = cumulative[-1]
    samples = np.arange(0, total, total / 600)
    xy = np.c_[np.interp(samples, cumulative, closed[:, 0]), np.interp(samples, cumulative, closed[:, 1])]
    n, k = len(xy), 6
    heading = np.arctan2(*(np.roll(xy, -k, 0) - xy).T[::-1])
    turning = np.abs((np.roll(heading, -k) - heading + np.pi) % (2 * np.pi) - np.pi)
    straight = turning < .10
    if straight.all() or not straight.any():
        return []
    first = int(np.argmin(straight))
    runs, current = [], []
    for step in range(n):
        index = (first + step) % n
        if straight[index]:
            current.append(index)
        elif current:
            runs.append(current)
            current = []
    if current:
        runs.append(current)
    runs.sort(key=len, reverse=True)
    weights = [len(run) for run in runs[:top]]
    found = []
    for run, weight in zip(runs[:top], weights):
        found.append({'fraction': round(((run[-1] + 4) % n) / n, 4), 'share': None,
                      'straightFraction': round(len(run) / n, 4), 'weight': round(weight / sum(weights), 3)})
    return found


def outline_offset(points, positions):
    """Median distance of the cars from the outline, as a fraction of the lap length.

    Some archived races use coordinates shifted from the outline's. Their cars
    snap to the wrong part of the track, which looks like thousands of passes.
    """
    outline = _outline_xy(points)
    samples = [_position_samples(table) for table in positions.values()]
    samples = [table[~(table.X.eq(0) & table.Y.eq(0))][['X', 'Y']].iloc[::20] for table in samples if not table.empty]
    if not samples:
        return math.inf
    xy = np.vstack([table.to_numpy(dtype=float) for table in samples])
    nearest = np.concatenate([np.sqrt(((chunk[:, None, :] - outline[None, :, :]) ** 2).sum(axis=2)).min(axis=1)
                              for chunk in np.array_split(xy, len(xy) // 4096 + 1)])
    length = np.linalg.norm(np.diff(np.vstack([outline, outline[:1]]), axis=0), axis=1).sum()
    return float(np.median(nearest) / length)


def frozen_feed(laps, positions):
    """True when the position feed often held still while the cars were lapping normally.

    Only laps near each driver's usual pace count, so a red flag or a retired
    car parked beside the track is not mistaken for a broken feed.
    """
    shares = []
    for number, own in laps.groupby(laps.DriverNumber.map(lambda v: str(int(float(v))))):
        samples = _position_samples(positions.get(number, pd.DataFrame()))
        starts = pd.to_numeric(own.LapStartTimeSeconds, errors='coerce')
        times = pd.to_numeric(own.LapTimeSeconds, errors='coerce')
        usual = times <= 1.5 * times.median()
        if samples.empty or not usual.any():
            continue
        running = [frozen_share(samples[samples.seconds.between(start, start + time)])
                   for start, time in zip(starts[usual], times[usual]) if math.isfinite(start)]
        if running:
            shares.append(float(np.mean(running)))
    return bool(shares) and float(np.median(shares)) > MAX_FROZEN_SHARE


def _pool_races(found_by_race):
    """Pool passes so that every race with passes carries the same total weight."""
    return [{**item, 'weight': 1.0 / len(found)} for found in found_by_race for item in found]


def circuit_hotspots(root, year, event, points, venue=None, seasons=4):
    """Hotspots for a circuit from archived races, or the geometry fallback."""
    base = {'version': VERSION, 'source': 'geometry', 'races': [], 'passes': 0, 'hotspots': [],
            'message': 'No archived race with position telemetry at this circuit; cells sit at the ends of the longest straights.'}
    if not points:
        return {**base, 'message': 'No circuit outline is available, so no hotspots can be placed.'}
    archive = library.library_root(root)
    found_by_race, races, errors = [], [], []
    for pointer in sorted(archive.glob('[0-9][0-9][0-9][0-9]/detailed/*/session.json'), reverse=True):
        saved = library.read_json(pointer)
        source_year = saved.get('year')
        if (saved.get('status') != 'complete' or saved.get('session') != 'R' or not isinstance(source_year, int)
                or source_year > int(year) or source_year < int(year) - seasons):
            continue
        saved_venue = canonical_venue(saved.get('venue', {}), source_year)
        same = saved.get('event') == event
        if venue and venue.get('circuit_id') and saved_venue.get('circuit_id'):
            same = all(venue.get(key) == saved_venue.get(key) for key in ('circuit_id', 'layout_id') if venue.get(key))
        if not same:
            continue
        try:
            files = {info['table']: (file, info) for file, info in library.partition_files(pointer.parent, saved)}
            if 'laps' not in files:
                continue
            def read(table):
                file, info = files[table]
                if library.sha256(file) != info['sha256']:
                    raise ValueError(f'Archived {table} checksum failed; resume the download to repair it.')
                return pd.read_csv(file)
            positions = {table.split('_', 1)[1]: read(table) for table in files if table.startswith('position_')}
            if len(positions) < 2:
                continue
            status = read('track_status') if 'track_status' in files else None
            laps = read('laps').dropna(subset=['DriverNumber'])
            problem = ('frozen positions' if frozen_feed(laps, positions)
                       else 'shifted coordinates' if outline_offset(points, positions) > MAX_OUTLINE_OFFSET else None)
            found = [] if problem else race_passes(points, laps, positions, status)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            errors.append(str(exc))
            continue
        races.append({'year': source_year, 'event': saved.get('event'), 'passes': len(found),
                      'excluded': bool(problem), 'problem': problem})
        found_by_race.append(found)
    passes = _pool_races(found_by_race)
    if passes:
        used = [race for race in races if not race['excluded']]
        left_out = len(races) - len(used)
        return {**base, 'source': 'archive', 'races': races, 'passes': len(passes),
                'hotspots': hotspots_from_passes(passes),
                'lapOneShare': round(sum(p['lap'] == 1 for p in passes) / len(passes), 3),
                'message': f"{len(passes)} on-track passes in {len(used)} archived race{'s' if len(used) != 1 else ''} at this circuit, "
                           + (f"{left_out} left out for unreliable car positions, " if left_out else '')
                           + 'each race weighted equally, green-flag, pit laps excluded. A timing-sample proxy, not an official overtake count.'}
    fallback = {**base, 'hotspots': geometry_hotspots(points)}
    if errors:
        fallback['message'] += f' Archive error: {errors[0]}'
    return fallback
