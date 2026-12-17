import json
from datetime import datetime
from hashlib import sha256

from src.research_lab.prelock import audit_prelock


NOW = datetime.fromisoformat('2026-10-12T00:00:00Z')
LOCK = '2026-10-10T12:00:00Z'
RACE = '2026-10-11T12:00:00Z'


def calendar(root, sessions, year=2026):
    path = root / f'data/fantasy_market/schedules/{year}.json'
    path.parent.mkdir(parents=True)
    rows = [{'Season': year, 'GamedayId': 1, 'MeetingName': 'Example Grand Prix',
             'SessionType': kind, 'SessionStartDateISO8601': stamp} for kind, stamp in sessions]
    path.write_text(json.dumps({'Data': {'Value': rows}}), encoding='utf-8')


def frozen(root, job, stage='FP3', *, created='2026-10-10T11:55:00Z',
           cutoff='2026-10-10T11:30:00Z', category='prospective',
           evidence='completed_session_data', race=RACE, year=2026, corrupt=False):
    folder = root / 'outputs/app_runs' / job / 'frozen'
    folder.mkdir(parents=True)
    summary = b'Driver\nAAA\n'
    manifest = {'created_at_utc': created, 'category': category,
                'context': {'year': year, 'round': 1, 'event': 'Example Grand Prix',
                            'session': stage, 'race_start_utc': race, 'data_cutoff_utc': cutoff,
                            'session_evidence': {stage: evidence}},
                'files': {'simulation_summary.csv': sha256(summary).hexdigest()}}
    (folder / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    (folder / 'simulation_summary.csv').write_bytes(b'broken' if corrupt else summary)


def test_audit_counts_exclusions_and_keeps_latest_verified_stage(tmp_path):
    calendar(tmp_path, [('Qualifying', '2026-10-10T20:00:00+08:00'), ('Race', RACE)])
    frozen(tmp_path, 'earlier', created='2026-10-10T11:45:00Z')
    frozen(tmp_path, 'eligible')
    frozen(tmp_path, 'at-lock', created=LOCK)
    frozen(tmp_path, 'after-lock', created='2026-10-10T12:00:01Z')
    frozen(tmp_path, 'invalid-clock', cutoff=LOCK)
    frozen(tmp_path, 'unconfirmed-fp3', evidence='schedule_fallback_3h')
    frozen(tmp_path, 'qualifying', stage='Q')
    frozen(tmp_path, 'retrospective', category='retrospective')
    frozen(tmp_path, 'tampered', corrupt=True, created='2026-10-10T11:57:00Z')
    frozen(tmp_path, 'different-race', race='2026-10-11T13:00:00Z')
    files = {path: path.read_bytes() for path in tmp_path.rglob('*') if path.is_file()}

    weekend, = audit_prelock(tmp_path, now=NOW)['weekends']

    assert weekend['lock_utc'] == '2026-10-10T12:00:00+00:00'
    assert weekend['stages']['FP3']['job_id'] == 'eligible'
    assert weekend['stages']['FP3']['seconds_before_lock'] == 300
    assert weekend['exclusions'] == {'finished_at_or_after_lock': 2, 'invalid_timeline': 1,
                                     'unconfirmed_session': 1, 'outside_prelock_stages': 1,
                                     'outside_prospective': 1, 'invalid_snapshot': 1, 'calendar_mismatch': 1}
    assert {path: path.read_bytes() for path in tmp_path.rglob('*') if path.is_file()} == files


def test_sprint_audit_requires_known_lock_and_can_use_pc_calendar(tmp_path):
    pc = tmp_path / 'pc'
    sessions = [('Sprint Qualifying', '2026-10-10T11:00:00Z'), ('Sprint', LOCK), ('Race', RACE)]
    calendar(pc, sessions)
    calendar_2027 = pc / 'data/fantasy_market/schedules/2027.json'
    rows = json.loads((calendar_2027.parent / '2026.json').read_text(encoding='utf-8'))
    for row in rows['Data']['Value']:
        row['Season'] = 2027
    calendar_2027.write_text(json.dumps(rows), encoding='utf-8')
    frozen(tmp_path, 'sq-local', stage='SQ')
    frozen(pc, 'sq-pc', stage='SQ', created='2026-10-10T11:56:00Z')
    frozen(pc, 'sq-unknown', stage='SQ', year=2027)
    frozen(pc, 'fp3-pc')

    unknown, known = audit_prelock(tmp_path, pc, now=NOW)['weekends']

    assert known['lock_session'] == 'Sprint'
    assert known['stages']['SQ']['job_id'] == 'sq-pc'
    assert known['exclusions'] == {'outside_prelock_stages': 1}
    assert unknown['lock_utc'] is None
    assert unknown['stages'] == {}
    assert unknown['exclusions'] == {'lock_unavailable': 1}
