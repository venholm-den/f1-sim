import math

import numpy as np
import pandas as pd

from src.app_services import track_hotspots as th


def _oval(n=200):
    """A long oval: straights along y=0 and y=200, bends at both ends."""
    pts = []
    for i in range(n):
        t = i / n
        if t < .35:
            pts.append((1000 * t / .35, 0))
        elif t < .5:
            a = (t - .35) / .15 * math.pi
            pts.append((1000 + 100 * math.sin(a), 100 - 100 * math.cos(a)))
        elif t < .85:
            pts.append((1000 - 1000 * (t - .5) / .35, 200))
        else:
            a = (t - .85) / .15 * math.pi
            pts.append((-100 * math.sin(a), 100 + 100 * math.cos(a)))
    return [{'x': float(x), 'y': float(y)} for x, y in pts]


def _xy(points, fraction):
    xy = np.array([(p['x'], p['y']) for p in points])
    position = float(fraction) % 1 * len(xy)
    i = int(position) % len(xy)
    w = position - int(position)
    return xy[i] * (1 - w) + xy[(i + 1) % len(xy)] * w


def _car(points, number, lap_times, offset):
    """Position samples and laps for a car that starts `offset` laps behind the line."""
    rows, laps, t, distance = [], [], 0.0, -offset
    lap_start = 0.0
    lap = 1
    for duration in lap_times:
        laps.append({'DriverNumber': number, 'LapNumber': lap, 'LapStartTimeSeconds': lap_start,
                     'LapTimeSeconds': duration, 'PitIn': False, 'PitOut': False})
        lap_start += duration
        lap += 1
    times = np.arange(0, sum(lap_times), .25)
    starts = np.cumsum([0] + list(lap_times))
    for time in times:
        k = np.searchsorted(starts, time, side='right') - 1
        fraction = (time - starts[k]) / lap_times[k] - offset
        x, y = _xy(points, fraction)
        rows.append({'SessionTime': time, 'X': x, 'Y': y})
    return pd.DataFrame(rows), pd.DataFrame(laps)


def test_pass_is_located_where_the_faster_car_gets_by():
    points = _oval()
    # Car 1 starts just ahead; car 2 is quicker and catches it during lap 3.
    slow, laps_slow = _car(points, 1, [100.0] * 4, 0.0)
    fast, laps_fast = _car(points, 2, [99.0] * 4, 0.02)
    # Make the timing table start both cars at time 0 on lap 1.
    passes = th.race_passes(points, pd.concat([laps_slow, laps_fast]), {'1': slow, '2': fast})
    assert len(passes) == 1
    assert passes[0]['lap'] >= 2


def test_safety_car_period_blocks_passes():
    points = _oval()
    slow, laps_slow = _car(points, 1, [100.0] * 4, 0.0)
    fast, laps_fast = _car(points, 2, [99.0] * 4, 0.02)
    status = pd.DataFrame({'Time': [0.0], 'Status': [4]})
    assert th.race_passes(points, pd.concat([laps_slow, laps_fast]), {'1': slow, '2': fast}, status) == []


def test_hotspots_pick_separated_peaks_with_shares():
    passes = ([{'fraction': .30, 'lap': 1}] * 6 + [{'fraction': .31, 'lap': 5}] * 4
              + [{'fraction': .70, 'lap': 9}] * 5 + [{'fraction': .05, 'lap': 3}] * 1)
    found = th.hotspots_from_passes(passes)
    assert found[0]['fraction'] == pytest_approx(.305, .02)
    assert found[0]['share'] == .625 and found[0]['lapOneShare'] == .6
    assert abs(found[1]['fraction'] - .70) < .02
    assert all(min(abs(a['fraction'] - b['fraction']), 1 - abs(a['fraction'] - b['fraction'])) >= th.PEAK_SEPARATION
               for i, a in enumerate(found) for b in found[i + 1:])


def pytest_approx(value, tolerance):
    class Near:
        def __eq__(self, other):
            return abs(other - value) <= tolerance
    return Near()


def test_geometry_fallback_finds_the_ends_of_the_straights():
    found = th.geometry_hotspots(_oval(400))
    assert len(found) >= 2
    ends = sorted(f['fraction'] for f in found[:2])
    assert abs(ends[0] - .35) < .05 and abs(ends[1] - .85) < .05


def test_circuit_hotspots_without_archive_uses_geometry(tmp_path):
    result = th.circuit_hotspots(tmp_path, 2027, 'Test Grand Prix', _oval(400))
    assert result['source'] == 'geometry' and result['hotspots']
    assert th.circuit_hotspots(tmp_path, 2027, 'Test Grand Prix', [])['hotspots'] == []


def test_races_count_equally_and_strongest_hotspot_comes_first():
    found = [[{'fraction': .1, 'lap': 2}] * 60, [{'fraction': .5, 'lap': 2}] * 50,
             [{'fraction': .5, 'lap': 1}] * 400]
    spots = th.hotspots_from_passes(th._pool_races(found))
    assert [round(s['fraction'], 1) for s in spots] == [.5, .1]
    assert spots[0]['share'] == pytest_approx(2 / 3, .01)
    assert spots[0]['lapOneShare'] == pytest_approx(.5, .01)


def test_shifted_coordinates_are_recognised():
    points = _oval()
    car, _ = _car(points, 1, [100.0] * 4, 0.0)
    shifted = car.assign(X=car.X + 60, Y=car.Y + 60)
    assert th.outline_offset(points, {'1': car}) < th.MAX_OUTLINE_OFFSET
    assert th.outline_offset(points, {'1': shifted}) > th.MAX_OUTLINE_OFFSET
    assert th.outline_offset(points, {}) == math.inf


def test_frozen_feed_is_recognised():
    points = _oval()
    car, laps = _car(points, 1, [100.0] * 4, 0.0)
    held = car.assign(X=car.X.iloc[::4].reindex(car.index).ffill(), Y=car.Y.iloc[::4].reindex(car.index).ffill())
    assert not th.frozen_feed(laps, {'1': car})
    assert th.frozen_feed(laps, {'1': held})


def test_red_flag_and_retired_cars_are_not_a_frozen_feed():
    points = _oval()
    car, laps = _car(points, 1, [100.0, 100.0, 3000.0, 100.0, 100.0], 0.0)
    stopped = car.SessionTime.between(210, 3190)
    car.loc[stopped, ['X', 'Y']] = car.loc[stopped, ['X', 'Y']].iloc[0].to_numpy()
    parked, _ = _car(points, 2, [100.0] * 30, 0.0)
    parked.loc[parked.SessionTime > 200, ['X', 'Y']] = [500.0, 0.0]
    own = laps.iloc[:2].assign(DriverNumber=2)
    assert not th.frozen_feed(pd.concat([laps, own]), {'1': car, '2': parked})
