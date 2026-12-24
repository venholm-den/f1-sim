from datetime import datetime, timedelta, timezone
import json
import sys

import pytest

from scripts import fantasy_prelock, forecast_runtime
from src import fantasy_market as market
from src.app_services import fantasy_decisions as decisions


LOCK = datetime(2026, 12, 5, 14, tzinfo=timezone.utc)
CODES = ['AAA', 'BBB', 'CCC', 'DDD', 'EEE', 'ONE', 'TWO']


def feed(url):
    if '/schedule/' in url:
        return {'Data': {'Value': [
            {'Season': 2026, 'GamedayId': 23, 'MeetingName': 'Example', 'GDIsCurrent': 1,
             'GDStatus': 0, 'SessionType': name, 'SessionStartDateISO8601': stamp.isoformat()}
            for name, stamp in [('Race', LOCK + timedelta(days=1)), ('Qualifying', LOCK)]
        ]}}
    assert '/drivers/' in url
    return {'Data': {'Value': [
        {'PlayerId': i, 'DriverTLA': code, 'PositionName': 'Driver' if i < 5 else 'Constructor',
         'FUllName': code, 'TeamName': 'ONE', 'Value': 10, 'IsActive': '1'}
        for i, code in enumerate(CODES)
    ]}}


def test_response_timestamp_and_schedule_provenance(tmp_path):
    now = LOCK - timedelta(seconds=1)
    def slow_fetch(url):
        nonlocal now
        if '/drivers/' in url:
            now += timedelta(seconds=3)
        return feed(url)
    market.collect(tmp_path, official_only=True, fetch=slow_fetch, clock=lambda: now)
    rows, index, errors = market.history(tmp_path)
    assert not errors
    record = index['captures']['official_2026_23']
    assert market.instant(record['requested_at']) < LOCK < market.instant(record['received_at'])
    assert all(market.instant(row['captured_at']) == now for row in rows)
    folder = market.archive_root(tmp_path) / 'schedules/revisions/2026'
    version = folder / (record['schedule_sha256'] + '.json')
    assert json.loads(version.read_text()) == feed('test/schedule/')
    version.write_text('tampered fixture')
    assert market.history(tmp_path)[2]


@pytest.mark.parametrize('mode', ['ok', 'late_quote', 'late_save', 'network', 'no_team', 'late_start', 'moved_lock', 'two_slots'])
def test_tick_uses_real_packet_and_never_backdates(tmp_path, monkeypatch, mode):
    now = LOCK - timedelta(hours=2)
    local, pc = tmp_path / 'team', tmp_path / 'pc'
    monkeypatch.setattr(market, 'utc_now', lambda: now)
    monkeypatch.setattr(decisions, 'utc_now', lambda: now)
    market.collect(pc, official_only=True, fetch=feed)
    event = decisions._weekend(pc, now)
    if mode != 'no_team':
        decisions.starting_team(local, pc, 'T1', dict(current=CODES, bank=1, budget=None,
                                                      free_transfers=1, held_boost='AAA'), event)
    if mode == 'two_slots':
        decisions.starting_team(local, pc, 'T2', dict(current=CODES, bank=1, budget=None,
                                                      free_transfers=1, held_boost='BBB'), event)
    initial = now
    def projections(*args, **kwargs):
        nonlocal now
        if mode == 'late_save' and kwargs.get('draw_files') is not None:
            projections.calls += 1
            if projections.calls == 2:
                now = LOCK - timedelta(minutes=14)
        pool = [dict(code=code, price=10, points=10, team='ONE') for code in CODES]
        return {'FP3': dict(created_at=initial.isoformat(), forecast_cutoff=initial.isoformat(),
                            session_evidence='completed_session_data', drivers=pool[:5], constructors=pool[5:])}, {}
    projections.calls = 0
    monkeypatch.setattr(decisions, '_projections', projections)
    actual_collect = market.collect
    def refresh(*args, **kwargs):
        nonlocal now
        assert kwargs['force'] and kwargs['official_only']
        if mode == 'network':
            raise OSError('private details')
        if mode == 'late_quote':
            now = LOCK - timedelta(minutes=14)
        def live(url):
            response = feed(url)
            if mode == 'moved_lock' and '/schedule/' in url:
                response['Data']['Value'][1]['SessionStartDateISO8601'] = (LOCK + timedelta(minutes=30)).isoformat()
            return response
        return actual_collect(*args, **kwargs, fetch=live)
    monkeypatch.setattr(market, 'collect', refresh)
    assert fantasy_prelock.deadline_tick(local, pc)['status'] == 'not_due'
    now = LOCK - timedelta(minutes=14 if mode == 'late_start' else 18)
    result = fantasy_prelock.deadline_tick(local, pc)
    packets = list((local / 'outputs/fantasy_decisions').glob('comparison*.json'))
    if mode == 'two_slots':
        assert result['status'] == 'saved' and len(packets) == 2
        assert set(result['teams']) == {'T1', 'T2'}
        assert {decisions.replay_decision(p)['lineups']['Keep']['boost'] for p in packets} == {'AAA','BBB'}
    elif mode == 'ok':
        assert result['status'] == 'saved', result
        assert len(packets) == 1 and decisions.replay_decision(packets[0])['saved_at'] == now.isoformat()
        assert json.loads(packets[0].read_text())['market_capture']['schedule_sha256'] == result['schedule_sha256']
        now += timedelta(minutes=2)
        assert fantasy_prelock.deadline_tick(local, pc)['status'] == 'already_saved'
        assert list((local / 'outputs/fantasy_decisions').glob('comparison*.json')) == packets
    else:
        assert not packets
        assert result['status'] == {'network':'refresh_failed', 'late_save':'partial',
                                     'moved_lock':'deadline_changed','no_team':'no_saved_teams'}.get(mode, 'missed_cutoff')
        assert 'private details' not in str(result)


@pytest.mark.parametrize('mode,module', [('fp3','fp3_fantasy_shadow'), ('prelock','fantasy_prelock'),
                                         ('practice-grid','practice_grid_trial'), ('boxbox','prelock_fantasy_backtest')])
def test_verified_runtime_routes_packaged_modules(monkeypatch, tmp_path, mode, module):
    from src.app_services import prediction_trials
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(forecast_runtime, '__file__', str(tmp_path/'scripts/forecast_runtime.py'))
    monkeypatch.setattr(forecast_runtime, 'verify', lambda root: {'suite_sha256': 'abc'})
    monkeypatch.setattr(prediction_trials, 'read_suite', lambda root: (None, None, 'abc'))
    monkeypatch.setattr(sys, 'argv', ['forecast_runtime', mode, '--workspace', 'team'])
    calls = []
    monkeypatch.setattr(forecast_runtime.runpy, 'run_module', lambda name, **kwargs: calls.append((name, sys.argv)))
    assert forecast_runtime.main() == 0
    assert calls[0][0] == 'scripts.' + module
    assert calls[0][1][1:3] == ['--workspace', 'team']


def test_poller_sends_alerts_only_inside_the_window(monkeypatch, tmp_path):
    from src.app_services import fantasy_alerts
    calls = []
    monkeypatch.setattr(fantasy_alerts, 'run_alerts',
                        lambda local, market, **kw: calls.append(kw) or {'status': 'checked', 'requires_review': False})
    monkeypatch.setattr(fantasy_prelock, 'deadline_tick', lambda local, market: {'status': 'not_due'})
    assert fantasy_prelock.poll(tmp_path, tmp_path, discord=True) == {'status': 'not_due'}
    assert not calls
    monkeypatch.setattr(fantasy_prelock, 'deadline_tick', lambda local, market: {'status': 'saved', 'requires_review': False})
    assert fantasy_prelock.poll(tmp_path, tmp_path)['status'] == 'saved'
    assert not calls
    result = fantasy_prelock.poll(tmp_path, tmp_path, discord=True)
    assert calls == [{'discord_enabled': True}]
    assert result['fantasy_alerts']['status'] == 'checked' and result['requires_review'] is False


def test_poller_skips_a_run_while_the_hourly_runner_holds_the_lock(monkeypatch, tmp_path):
    def busy(local, market):
        raise RuntimeError('Fantasy collection is already running.')
    monkeypatch.setattr(fantasy_prelock, 'deadline_tick', busy)
    assert fantasy_prelock.poll(tmp_path, tmp_path, discord=True) == {'status': 'busy'}


def test_poller_rejects_discord_without_tick(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, 'argv', ['fantasy_prelock', '--workspace', str(tmp_path), '--discord'])
    with pytest.raises(SystemExit):
        fantasy_prelock.main()


def test_windowless_interpreter_beside_the_sealed_one_is_accepted(tmp_path):
    sealed = tmp_path/'venv/Scripts/python.exe'
    assert forecast_runtime.same_interpreter(sealed, sealed)
    assert forecast_runtime.same_interpreter(sealed.with_name('pythonw.exe'), sealed)
    assert not forecast_runtime.same_interpreter(tmp_path/'other/Scripts/pythonw.exe', sealed)
    assert not forecast_runtime.same_interpreter(sealed.with_name('python3.exe'), sealed)
