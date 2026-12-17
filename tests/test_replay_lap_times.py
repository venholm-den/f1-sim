import json

import pandas as pd

from scripts import benchmark_grid_influence as archive


def test_missing_lap_keeps_index_without_entering_duration_conversion(tmp_path, monkeypatch):
    folder = tmp_path / 'data/historical_library/2025/detailed/race'
    folder.mkdir(parents=True)
    files = {}
    for table, content in [('laps', 'Driver,LapTimeSeconds\nA,81.5\nB,\nC,82.25\n'),
                           ('results', 'Abbreviation,Position\nA,1\nB,2\nC,3\n')]:
        path = folder / f'{table}.csv'
        path.write_text(content)
        files[path.name] = dict(table=table, bytes=path.stat().st_size, sha256=archive.sha256(path))
    manifest = dict(year=2025, round=1, event='Example', session='R', status='complete', files=files)
    (folder / 'session.json').write_text(json.dumps(manifest))
    monkeypatch.setattr(archive, 'apply_outcome_evidence', lambda results, _: results)
    monkeypatch.setattr(archive, 'calibration_venue', lambda _: ('Example', None))
    original = pd.to_timedelta

    def checked(values, unit):
        assert values.notna().all()
        return original(values, unit=unit)

    monkeypatch.setattr(pd, 'to_timedelta', checked)
    races, _, _, failures, _ = archive.load_archive(tmp_path, [2025])
    assert not failures
    times = races[0].sessions['R'].laps.LapTime
    assert times.iloc[0].total_seconds() == 81.5
    assert pd.isna(times.iloc[1])
    assert times.iloc[2].total_seconds() == 82.25
