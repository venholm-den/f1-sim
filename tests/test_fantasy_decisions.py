from datetime import datetime, timedelta, timezone
import json
import os
from hashlib import sha256

import pytest
import pandas as pd

from src.app_services import fantasy_decisions as decisions
from src.app_services.beta import freeze_snapshot, verified_snapshot
from src.fantasy_draws import FANTASY_DRAWS_FILE, save_fantasy_draws
from src.sprint import FP1_GRID_SOURCE, SQ_GRID_SOURCE, SPRINT_GRID_FILE


def test_sprint_comparison_uses_only_prelock_fp1_with_sprint_points(tmp_path, monkeypatch):
    lock = datetime(2026, 5, 22, 20, 30, tzinfo=timezone.utc)
    now = lock - timedelta(minutes=15)
    event = {'season': 2026, 'round': 5, 'event': 'Canadian Grand Prix', 'lock': lock.isoformat(),
             'open': True, 'sprint': True}
    codes = ['AAA', 'BBB', 'CCC', 'DDD', 'EEE', 'ONE', 'TWO']
    quote = [{'source': 'official', 'season': '2026', 'round': '5', 'code': code, 'name': code,
              'asset_id': str(i), 'asset_type': 'driver' if i < 5 else 'constructor',
              'price': '10', 'source_url': 'official quote', 'is_active': 'true',
              'points_status': 'unavailable', 'captured_at': now.isoformat()}
             for i, code in enumerate(codes)]
    drivers = pd.DataFrame({'Driver': codes[:5], 'Team': ['ONE'] * 5, 'avg_fantasy_points': [10.] * 5})
    pd.DataFrame({'Team': codes[5:], 'avg_constructor_points': [10., 10.]}).to_csv(
        tmp_path/'fantasy_constructor_summary.csv', index=False)
    path = tmp_path/'simulation_summary.csv'

    def write_forecast(frame, stage='FP1', evidence='completed_session_data'):
        frame.to_csv(path, index=False)
        os.utime(tmp_path/'fantasy_constructor_summary.csv', (now.timestamp(), now.timestamp()))
        (tmp_path/'manifest.json').write_text(json.dumps({'category': 'prospective', 'created_at_utc': now.isoformat(),
            'context': {'year': 2026, 'event': event['event'], 'session': stage, 'round': 5,
                        'data_cutoff_utc': now.isoformat(), 'session_evidence': {stage: evidence}},
            'files': {path.name: sha256(path.read_bytes()).hexdigest()}}))

    run = dict(context={'year': 2026, 'round': 5, 'event': event['event'], 'session': 'FP1'},
               category='prospective', created_at=now.isoformat(), job_id='fp1',
               frozen_dir=str(tmp_path), output_dir=str(tmp_path))
    monkeypatch.setattr(decisions, '_weekend', lambda *_: event)
    monkeypatch.setattr(decisions, 'forecast_feed', lambda *_: {'runs': [
        {**run, 'context': {**run['context'], 'session': 'FP3'}},
        {**run, 'created_at': lock.isoformat()}, run]})
    plan = {'current': codes, 'held_boost': 'AAA', 'bank': 0, 'budget': 100,
            'free_transfers': 0, 'boost': True, 'include': [], 'exclude': []}

    write_forecast(drivers)
    preview = decisions._decision(tmp_path, tmp_path, quote, plan, now)
    assert not preview['lineups'] and 'Sprint points' in preview['notes']['FP1']
    write_forecast(drivers.assign(avg_sprint_fantasy_points=2.), evidence='schedule_fallback_3h')
    preview = decisions._decision(tmp_path, tmp_path, quote, plan, now)
    assert not preview['lineups'] and 'confirmed FP1' in preview['notes']['FP1']
    write_forecast(drivers.assign(avg_sprint_fantasy_points=2.))
    preview = decisions._decision(tmp_path, tmp_path, quote, plan, now)
    assert set(preview['lineups']) == {'Keep', decisions.FREE, decisions.PAID_ALLOWED}
    assert preview['primary_stage'] == 'FP1'
    assert preview['lineups'][decisions.FREE]['projected'] == {'FP1': 80.}

    event['sprint'] = False
    write_forecast(drivers, stage='FP2')
    fp2 = {**run, 'context': {**run['context'], 'session': 'FP2'}}
    monkeypatch.setattr(decisions, 'forecast_feed', lambda *_: {'runs': [
        {**fp2, 'context': {**fp2['context'], 'session': 'FP3'}, 'created_at': lock.isoformat()}, fp2]})
    preview = decisions._decision(tmp_path, tmp_path, quote, plan, now)
    assert preview['primary_stage'] == 'FP2'
    assert decisions._readiness(preview, plan, None, now)['forecast'] == 'fallback'

    write_forecast(drivers.iloc[:-1], stage='FP2')
    partial = decisions._decision(tmp_path, tmp_path, quote, {**plan, 'current': [], 'held_boost': ''}, now)
    assert not partial['lineups'] and 'roster differs' in partial['notes']['FP2']
    write_forecast(drivers, stage='FP2')
    manifest = json.loads((tmp_path/'manifest.json').read_text())
    manifest['context']['data_cutoff_utc'] = (now + timedelta(seconds=1)).isoformat()
    (tmp_path/'manifest.json').write_text(json.dumps(manifest))
    late = decisions._decision(tmp_path, tmp_path, quote, plan, now)
    assert not late['lineups'] and 'timing' in late['notes']['FP2']

    event['season'] = 2027
    assert 'verified 2027 Fantasy scoring rules' in decisions._decision(tmp_path, tmp_path, quote, plan, now)['message']


def test_starting_team_saves_each_slot_before_forecasts_and_flags_inactive(tmp_path, monkeypatch):
    from scripts.prelock_fantasy_backtest import held_plan

    lock = datetime(2026, 12, 5, 14, tzinfo=timezone.utc)
    now = lock - timedelta(hours=3)
    event = {'season': 2026, 'round': 23, 'event': 'Abu Dhabi Grand Prix', 'lock': lock.isoformat(), 'open': True}
    monkeypatch.setattr(decisions, '_weekend', lambda *_: event)
    monkeypatch.setattr(decisions, 'utc_now', lambda: now)
    codes = ['LEC', 'HAD', 'LAW', 'BOR', 'ALB', 'HIR', 'MER', 'FER']
    rows = [dict(source='official', season=2026, round=23, code=code, name=code, price='10.0',
                 captured_at=now.isoformat(), points_status='unavailable', asset_id=str(i),
                 asset_type='driver' if i < 6 else 'constructor', is_active=str(code != 'HIR'))
            for i, code in enumerate(codes)]
    monkeypatch.setattr(decisions, 'history', lambda _: (rows, {}, []))
    monkeypatch.setattr(decisions, '_projections', lambda *_: pytest.fail('Saving must not read forecasts'))
    plan = {'current': codes[:5] + codes[-2:], 'held_boost': 'LEC', 'bank': 1, 'free_transfers': 3}
    decisions.starting_team(tmp_path, tmp_path, 'T2', plan, event)
    now += timedelta(minutes=1)
    inactive = {**plan, 'current': codes[1:]}
    inactive['held_boost'] = 'HAD'
    data = decisions.starting_team(tmp_path, tmp_path, 'T1', inactive, event)
    assert not next(row for row in data['assets'] if row['code'] == 'HIR')['active']
    assert decisions.starting_team(tmp_path, tmp_path)['saved'] == data['saved']
    assert data['saved']['T1']['plan']['current'] == codes[1:]
    context = {'year': 2026, 'round': 23, 'event': event['event']}
    assert held_plan(tmp_path, context, lock, now)[2]['current'] == plan['current']
    with pytest.raises(ValueError, match='active held driver'):
        decisions.starting_team(tmp_path, tmp_path, 'T1', {**inactive, 'held_boost': 'HIR'}, event)
    now = lock
    with pytest.raises(ValueError, match='lock has passed'):
        decisions.starting_team(tmp_path, tmp_path, 'T2', plan, event)


def test_saved_comparison_penalizes_swaps_and_uses_final_official_points(tmp_path, monkeypatch):
    lock = datetime(2026, 11, 28, 18, tzinfo=timezone.utc)
    now = lock - timedelta(minutes=25)
    codes = ['AAA', 'BBB', 'CCC', 'DDD', 'EEE', 'FFF', 'ONE', 'TWO']
    held = codes[:5] + codes[-2:]
    schedule = decisions.archive_root(tmp_path) / 'schedules'
    schedule.mkdir(parents=True)
    sessions = [{'Season': '2026', 'GamedayId': 22, 'MeetingName': 'Qatar Grand Prix',
                 'SessionType': kind, 'SessionStartDateISO8601': start.isoformat()}
                for kind, start in [('Qualifying', lock), ('Race', lock + timedelta(hours=22))]]
    (schedule / '2026.json').write_text(json.dumps({'Data': {'Value': sessions}}), encoding='utf-8')

    rows = [{'source': 'official', 'season': '2026', 'round': '22', 'code': code,
             'asset_id': str(index), 'asset_type': 'driver' if index < 6 else 'constructor',
             'price': '10', 'source_url': 'official quote', 'is_active': 'true', 'actual_points': '',
             'points_status': 'unavailable', 'captured_at': (now - timedelta(minutes=30)).isoformat()}
            for index, code in enumerate(codes)]
    monkeypatch.setattr(decisions, 'history', lambda _: (rows, {}, []))
    monkeypatch.setattr(decisions, 'utc_now', lambda: now)

    def assets(scores):
        return [{'code': code, 'price': 10., 'points': score}
                for code, score in zip(codes, scores)]

    def projections(*_args, **_kwargs):
        return ({stage: {'drivers': values[:6], 'constructors': values[6:]}
                 for stage, values in [('FP2', assets([10, 7, 7, 7, 7, -10, 8, 8])),
                                       ('FP3', assets([10, 7, 7, 7, 7, 30, 8, 8]))]}, {})

    monkeypatch.setattr(decisions, '_projections', projections)
    plan = {'current': held, 'held_boost': 'AAA', 'bank': 0, 'budget': 100,
            'free_transfers': 0, 'boost': True, 'include': [], 'exclude': []}
    preview = decisions.comparison(tmp_path, tmp_path, plan)
    free = preview['lineups'][decisions.FREE]
    swap = preview['lineups'][decisions.PAID_ALLOWED]
    assert preview['primary_stage'] == 'FP3'
    assert free['transfers_in'] == [] and free['bank_left'] == 0
    assert swap['transfers_in'] == ['FFF']
    assert swap['transfer_penalty'] == -10
    assert swap['projected'] == {'FP2': 17, 'FP3': 97}
    assert swap['gain'] == {'FP2': -47, 'FP3': 33}
    assert preview['selected_action'] == decisions.PAID_ALLOWED
    pools, _ = projections()
    pools['FP2']['drivers'].pop()
    choices, _ = decisions.transfer_comparison(pools, plan, 'FP3')
    assert choices[decisions.PAID_ALLOWED]['projected'] == {'FP3': 97}
    assert choices[decisions.PAID_ALLOWED]['transfers_in'] == ['FFF']
    forced = decisions.comparison(tmp_path, tmp_path, {**plan, 'include': ['FFF']})
    assert decisions.FREE not in forced['lineups']
    assert forced['lineups']['Keep'] == preview['lineups']['Keep']

    token = preview['save_token']
    with pytest.raises(ValueError, match='comparison changed'):
        decisions.comparison(tmp_path, tmp_path, {**plan, 'held_boost': 'BBB'}, token)
    changed_lock = [dict(session) for session in sessions]
    changed_lock[0]['SessionStartDateISO8601'] = (lock - timedelta(minutes=5)).isoformat()
    with (schedule / '2026.json').open('w', encoding='utf-8') as stream:
        json.dump({'Data': {'Value': changed_lock}}, stream)
    with pytest.raises(ValueError, match='comparison changed'):
        decisions.comparison(tmp_path, tmp_path, plan, token)
    (schedule / '2026.json').write_text(json.dumps({'Data': {'Value': sessions}}), encoding='utf-8')
    capture = decisions.comparison(tmp_path, tmp_path, plan, token)
    assert capture['save_status'] == 'saved'
    saved = capture['saved']
    assert len(saved) == 1 and saved[0]['actual'] == {}
    assert decisions.comparison(tmp_path, tmp_path, plan, token)['save_status'] == 'already_saved'
    files = list((tmp_path/'outputs/fantasy_decisions').glob('*.json'))
    assert len(files) == 1

    now = lock
    assert decisions.comparison(tmp_path, tmp_path, plan, token)['save_status'] == 'already_saved'
    with pytest.raises(ValueError, match='team lock'):
        decisions.comparison(tmp_path, tmp_path, plan, forced['save_token'])

    # Score the asset IDs stored with the quote even if inactive aliases share a code.
    rows = [{**row, 'points_status': 'completed', 'actual_points': score}
            for row, score in zip(rows, [10, 10, 10, 10, 10, -5, 8, 8])]
    assert decisions.comparison(tmp_path, tmp_path, plan)['saved'][0]['actual'] == {}
    now = lock + timedelta(days=3)
    rows = [{**row, 'captured_at': now.isoformat()} for row in rows]
    rows.append({**rows[5], 'asset_id': '99', 'actual_points': 0, 'is_active': 'false'})
    actual = decisions.comparison(tmp_path, tmp_path, plan)['saved'][0]['actual']
    assert actual[decisions.PAID_ALLOWED] == {'points': 36, 'boost_points': -5, 'gain': -40,
        'asset_delta': -15, 'boost_delta': -15, 'transfer_penalty': -10}
    assert actual[decisions.FREE] == {'points': 76, 'boost_points': 10, 'gain': 0,
        'asset_delta': 0, 'boost_delta': 0, 'transfer_penalty': 0}


def test_auto_capture_requires_a_recent_quote_and_can_be_retried(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    now = datetime(2026, 12, 5, 13, 45, tzinfo=timezone.utc)
    event = {'season': 2026, 'round': 23, 'event': 'Abu Dhabi Grand Prix',
             'lock': (now + timedelta(minutes=15)).isoformat(), 'open': True}
    plan = {'current': ['AAA'], 'bank': 0, 'free_transfers': 0, 'held_boost': 'AAA', 'team_slot': 'T1'}
    monkeypatch.setattr(decisions, 'utc_now', lambda: now)
    monkeypatch.setattr(decisions, '_weekend', lambda *_: event)
    monkeypatch.setattr(decisions, 'history', lambda _: ([], {}, []))
    decisions._save(tmp_path, {'weekend': event, 'record_type': 'starting_team',
                              'team_slot': 'T1', 'plan': plan}, now - timedelta(hours=1))
    captured = now - timedelta(hours=7)
    monkeypatch.setattr(decisions, '_decision', lambda *_: {'weekend': event, 'quote_valid': True,
        'quote_time': captured.isoformat(), 'projections': {'FP2': {}}, 'lineups': {'Keep': {}},
        'primary_stage': 'FP2', 'plan': plan})
    stale = decisions.capture_saved_teams(tmp_path, tmp_path, save=True)['teams']['T1']
    assert stale['readiness']['prices'] == 'stale' and stale['save_status'] is None
    captured = now - timedelta(minutes=3)
    assert decisions.capture_saved_teams(tmp_path, tmp_path)['teams']['T1']['save_status'] is None
    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(lambda _: decisions.capture_saved_teams(tmp_path, tmp_path, save=True), range(2)))
    assert sorted(result['teams']['T1']['save_status'] for result in results) == ['already_saved', 'saved']
    files = list((tmp_path/'outputs/fantasy_decisions').glob('comparison-*.json'))
    assert len(files) == 1 and json.loads(files[0].read_text())['saved_at'] == now.isoformat()


@pytest.mark.parametrize('stage', ['FP1', 'SQ'])
def test_sprint_package_replays_offline_and_checks_constructor_integrity(tmp_path, monkeypatch, stage):
    now = datetime(2026, 10, 10, 8, 45, tzinfo=timezone.utc)
    lock = now + timedelta(minutes=15)
    context = {'year': 2026, 'round': 17, 'event': 'Singapore Grand Prix', 'session': stage,
               'race_start_utc': (lock + timedelta(days=1)).isoformat(),
               'data_cutoff_utc': (now - timedelta(hours=1)).isoformat(),
               'session_evidence': {key: 'completed_session_data' for key in ('FP1', stage)}}
    event = {'season': 2026, 'round': 17, 'event': context['event'], 'lock': lock.isoformat(),
             'open': True, 'sprint': True}
    forecast = tmp_path/'forecast'
    source = forecast/'source'
    source.mkdir(parents=True)
    codes = ['AAA', 'BBB', 'CCC', 'DDD', 'EEE', 'ONE', 'TWO']
    if stage == 'SQ':
        (forecast/SPRINT_GRID_FILE).write_text(json.dumps({
            'requested_session': 'SQ', 'grand_prix_session': 'FP1', 'source': SQ_GRID_SOURCE,
            'classification_completed_at_utc': (now - timedelta(hours=2)).isoformat(),
            'feature_cutoff_utc': context['data_cutoff_utc'], 'fallback_reason': None,
            'positions': {code: index for index, code in enumerate(codes[:5], 1)},
        }))
        driver_draws = pd.DataFrame(
            [(sim, code, points) for i, code in enumerate(codes[:5])
             for sim, points in enumerate([i + 10] * 4 if code != 'EEE' else [2, 14, 16, 24])],
            columns=['sim_id', 'Driver', 'fantasy_points'])
        team_draws = pd.DataFrame([(sim, code, 10.) for code in codes[5:] for sim in range(4)],
                                  columns=['sim_id', 'Team', 'constructor_fantasy_points'])
        save_fantasy_draws(forecast/FANTASY_DRAWS_FILE, driver_draws, team_draws)
    teams = 'Team,avg_constructor_points\nONE,10\nTWO,10\n'
    (forecast/'simulation_summary.csv').write_text('Driver,Team,avg_fantasy_points,avg_sprint_fantasy_points\n'
        + ''.join(f'{code},ONE,{i + 10},2\n' for i, code in enumerate(codes[:5])))
    (forecast/'fantasy_constructor_summary.csv').write_text(teams)
    (source/'fantasy_constructor_summary.csv').write_text('Team,avg_constructor_points\nONE,99\nTWO,99\n')
    created = now - timedelta(minutes=5)
    freeze_snapshot(forecast, context, now=created)
    assert 'fantasy_constructor_summary.csv' in verified_snapshot(forecast)['files']
    run = {'context': context, 'category': 'prospective', 'created_at': created.isoformat(),
           'job_id': 'sprint-fixture', 'frozen_dir': str(forecast/'frozen'), 'output_dir': str(source)}
    rows = [{'source': 'official', 'season': '2026', 'round': '17', 'event': context['event'], 'code': code,
             'asset_id': str(i), 'name': code, 'asset_type': 'driver' if i < 5 else 'constructor', 'price': '10',
             'source_url': 'official quote', 'is_active': 'true', 'points_status': 'unavailable',
             'captured_at': (now - timedelta(minutes=15)).isoformat()} for i, code in enumerate(codes)]
    monkeypatch.setattr(decisions, 'utc_now', lambda: now)
    monkeypatch.setattr(decisions, '_weekend', lambda *_: event)
    monkeypatch.setattr(decisions, 'history', lambda _: (rows, {}, []))
    monkeypatch.setattr(decisions, 'forecast_feed', lambda *_: {'runs': [run]})
    plan = {'current': codes, 'boost': True, 'include': [], 'exclude': [], 'budget': None,
            'bank': 0, 'free_transfers': 0, 'held_boost': 'AAA'}
    preview = decisions.comparison(tmp_path, tmp_path, plan)
    assert preview['lineups']['Keep']['projected'] == {stage: 90}
    assert preview['projections'][stage]['constructor_source'] == 'frozen'
    if stage == 'SQ':
        assert preview['lineups'][decisions.FREE]['gain'] == {'SQ': 4.}
        assert preview['keep_comparison']['win_chances'] == {decisions.BOOST_ONLY: .75, decisions.FREE: .75, decisions.PAID_ALLOWED: .75}
        assert preview['keep_comparison']['sample_size'] == 4
        assert preview['keep_comparison']['outcomes'][decisions.FREE] == pytest.approx(
            {'loss': .25, 'tie': 0., 'win': .75, 'p10': -4.4, 'p90': 11.6})
        legacy_comparison = {key: value for key, value in preview['keep_comparison'].items() if key != 'outcomes'}
        with monkeypatch.context() as legacy:
            legacy.setattr(decisions, 'compare_with_keep', lambda *args, **kwargs: legacy_comparison)
            assert decisions.comparison(tmp_path, tmp_path, plan)['save_token'] == preview['save_token']
    else:
        assert 'keep_comparison' not in preview
    assert decisions.comparison(tmp_path, tmp_path, plan, preview['save_token'])['save_status'] == 'saved'
    package, = (tmp_path/'outputs/fantasy_decisions').glob('comparison-*.json')
    (forecast/'frozen/fantasy_constructor_summary.csv').write_text('changed')
    with pytest.raises(ValueError, match='Frozen snapshot changed'):
        verified_snapshot(forecast)
    assert not decisions.comparison(tmp_path, tmp_path, plan)['lineups']
    replay = decisions.replay_decision(package)
    assert replay['lineups'] == preview['lineups']
    assert replay['selected_action'] == preview['selected_action'] == 'Keep'
    assert replay['lineups'][decisions.BOOST_ONLY]['gain'][stage] == 4.0
    assert replay.get('keep_comparison') == preview.get('keep_comparison')
    record = json.loads(package.read_text())
    # Previous packets have no selected action or standalone boost line.
    old = json.loads(package.read_text())
    old.pop('selected_action')
    old.pop('packet_sha256')
    old['version'] = 3
    old['lineups'].pop(decisions.BOOST_ONLY)
    old['packet_sha256'] = decisions._packet_digest(old)
    prior = tmp_path/'previous.json'
    prior.write_text(json.dumps(old))
    assert decisions.replay_decision(prior)['selected_action'] is None
    record['quote'][0]['price'] = '1'
    package.write_text(json.dumps(record))
    with pytest.raises(ValueError, match='package changed'):
        decisions.replay_decision(package)


def test_sprint_qualifying_only_supersedes_fp1_with_timely_complete_frozen_evidence(tmp_path, monkeypatch):
    lock = datetime(2026, 10, 10, 9, tzinfo=timezone.utc)
    now = lock - timedelta(seconds=1)
    event = {'season': 2026, 'round': 17, 'event': 'Singapore Grand Prix', 'lock': lock.isoformat(),
             'open': True, 'sprint': True}
    codes = ['AAA', 'BBB', 'CCC', 'DDD', 'EEE', 'ONE', 'TWO']
    quote = [{'source': 'official', 'season': '2026', 'round': '17', 'event': event['event'], 'code': code,
              'asset_id': str(i), 'asset_type': 'driver' if i < 5 else 'constructor', 'price': '10',
              'name': code, 'source_url': 'official quote', 'is_active': 'true',
              'points_status': 'unavailable', 'captured_at': (lock - timedelta(minutes=10)).isoformat()}
             for i, code in enumerate(codes)]

    def freeze(name, stage, created=now, source=SQ_GRID_SOURCE, points=10, missing_constructor=False):
        folder = tmp_path/name
        folder.mkdir()
        cutoff = lock - timedelta(minutes=5)
        context = {'year': 2026, 'round': 17, 'event': event['event'], 'session': stage,
                   'session_evidence': {key: 'completed_session_data' for key in ('FP1', stage)},
                   'race_start_utc': (lock + timedelta(days=1)).isoformat(), 'data_cutoff_utc': cutoff.isoformat()}
        (folder/'simulation_summary.csv').write_text('Driver,Team,avg_fantasy_points,avg_sprint_fantasy_points\n'
            + ''.join(f'{code},ONE,{points},2\n' for code in codes[:5]))
        (folder/'fantasy_constructor_summary.csv').write_text('Team,avg_constructor_points\nONE,10\n'
            + ('' if missing_constructor else 'TWO,10\n'))
        if stage == 'SQ':
            (folder/SPRINT_GRID_FILE).write_text(json.dumps({
                'requested_session': 'SQ', 'grand_prix_session': 'FP1', 'source': source,
                'classification_completed_at_utc': cutoff.isoformat() if source == SQ_GRID_SOURCE else None,
                'feature_cutoff_utc': cutoff.isoformat(),
                'fallback_reason': 'Timing unavailable.' if source == FP1_GRID_SOURCE else None,
                'positions': {code: index for index, code in enumerate(codes[:5], 1)},
            }))
        freeze_snapshot(folder, context, now=created)
        return {'context': context, 'category': 'prospective', 'created_at': created.isoformat(), 'job_id': name,
                'frozen_dir': str(folder/'frozen'), 'output_dir': str(folder)}

    fp1 = freeze('fp1', 'FP1')
    sq = freeze('sq', 'SQ', points=20)
    late = freeze('late', 'SQ', created=lock)
    partial = freeze('partial', 'SQ', missing_constructor=True)
    fallback = freeze('fallback', 'SQ', source=FP1_GRID_SOURCE)
    broken = freeze('broken', 'SQ')
    (tmp_path/'broken/frozen'/SPRINT_GRID_FILE).write_text('{}')
    monkeypatch.setattr(decisions, '_weekend', lambda *_: event)
    plan = {'current': codes, 'held_boost': 'AAA', 'bank': 0, 'budget': 100,
            'free_transfers': 0, 'boost': True, 'include': [], 'exclude': []}
    for ordered, primary in [([late, partial, broken, sq, fp1], 'SQ'),
                             ([late, broken, partial, fp1], 'FP1'), ([fallback], 'FP1')]:
        monkeypatch.setattr(decisions, 'forecast_feed', lambda *_: {'runs': ordered})
        preview = decisions._decision(tmp_path, tmp_path, quote, plan, now)
        assert preview['primary_stage'] == primary
        assert decisions._readiness(preview, plan, None, now)['forecast'] == (
            'ready' if primary == 'SQ' else 'fallback')
        if primary == 'SQ':
            assert preview['lineups']['Keep']['projected'] == {'FP1': 80, 'SQ': 140}
        elif ordered == [fallback]:
            assert preview['notes']['SQ'] == 'Timing unavailable.'


def test_sprint_lock_prefers_explicit_sprint_and_refuses_unknown_season():
    from src.fantasy_market import fantasy_lock_session

    sq, sprint, q = ({'SessionType': kind, 'SessionStartDateISO8601': stamp}
                     for kind, stamp in [('Sprint Qualifying', '2026-10-09T09:00:00Z'),
                                         ('Sprint', '2026-10-10T09:00:00Z'),
                                         ('Qualifying', '2026-10-10T13:00:00Z')])
    assert fantasy_lock_session(2026, [sq, sprint, q]) is sprint
    assert fantasy_lock_session(2026, [sq, q]) is sq
    assert fantasy_lock_session(2027, [sq, sprint, q]) is None
    assert fantasy_lock_session(2026, [q]) is q


def test_teams_overview_shows_each_saved_team_move_against_keep(tmp_path, monkeypatch):
    lock = datetime(2026, 11, 28, 18, tzinfo=timezone.utc)
    now = lock - timedelta(minutes=25)
    codes = ['AAA', 'BBB', 'CCC', 'DDD', 'EEE', 'FFF', 'ONE', 'TWO']
    schedule = decisions.archive_root(tmp_path) / 'schedules'
    schedule.mkdir(parents=True)
    sessions = [{'Season': '2026', 'GamedayId': 22, 'MeetingName': 'Qatar Grand Prix',
                 'SessionType': kind, 'SessionStartDateISO8601': start.isoformat()}
                for kind, start in [('Qualifying', lock), ('Race', lock + timedelta(hours=22))]]
    (schedule / '2026.json').write_text(json.dumps({'Data': {'Value': sessions}}), encoding='utf-8')
    rows = [{'source': 'official', 'season': '2026', 'round': '22', 'code': code, 'name': code,
             'asset_id': str(index), 'asset_type': 'driver' if index < 6 else 'constructor',
             'price': '10', 'source_url': 'official quote', 'is_active': 'true', 'actual_points': '',
             'points_status': 'unavailable', 'captured_at': (now - timedelta(minutes=30)).isoformat()}
            for index, code in enumerate(codes)]
    monkeypatch.setattr(decisions, 'history', lambda _: (rows, {}, []))
    monkeypatch.setattr(decisions, 'utc_now', lambda: now)
    points = [10, 7, 7, 7, 7, 30, 8, 8]
    monkeypatch.setattr(decisions, '_projections', lambda *_a, **_k: ({'FP3': {
        'drivers': [{'code': c, 'price': 10., 'points': p} for c, p in zip(codes[:6], points)],
        'constructors': [{'code': c, 'price': 10., 'points': p} for c, p in zip(codes[6:], points[6:])]}}, {}))

    empty = decisions.teams_overview(tmp_path, tmp_path)
    assert [team['slot'] for team in empty['teams']] == ['T1', 'T2', 'T3']
    assert all(team['saved_at'] is None for team in empty['teams'])

    held = codes[:5] + codes[-2:]
    decisions.starting_team(tmp_path, tmp_path, 'T1', {'current': held, 'held_boost': 'AAA', 'bank': 0,
                                                       'free_transfers': 0, 'budget': 100, 'include': [],
                                                       'exclude': [], 'boost': True}, empty['weekend'])
    teams = decisions.teams_overview(tmp_path, tmp_path)['teams']
    first, second, _tool = teams
    assert second['saved_at'] is None and first['held'] == held
    options = {option['name']: option for option in first['options']}
    assert options['Keep']['gain'] == 0
    assert options[decisions.PAID_ALLOWED]['transfers_in'] == ['FFF']
    assert options[decisions.PAID_ALLOWED]['gain'] == 33  # +23 swap, +20 boost on FFF, -10 penalty
    assert first['suggested'] == decisions.PAID_ALLOWED and first['primary_stage'] == 'FP3'


def test_tool_team_starts_each_weekend_from_its_last_frozen_pick(tmp_path, monkeypatch):
    now = datetime(2026, 11, 27, 12, tzinfo=timezone.utc)
    event = {'season': 2026, 'round': 22, 'event': 'Qatar Grand Prix',
             'lock': (now + timedelta(days=1)).isoformat(), 'open': True}
    codes = ['AAA', 'BBB', 'CCC', 'DDD', 'EEE', 'FFF', 'ONE', 'TWO']
    rows = [{'source': 'official', 'season': '2026', 'round': '22', 'code': code, 'name': code,
             'asset_id': str(i), 'asset_type': 'driver' if i < 6 else 'constructor', 'price': '10',
             'is_active': 'false' if code == 'FFF' else 'true', 'points_status': 'unavailable',
             'captured_at': (now - timedelta(minutes=5)).isoformat()} for i, code in enumerate(codes)]
    monkeypatch.setattr(decisions, 'utc_now', lambda: now)
    monkeypatch.setattr(decisions, '_weekend', lambda *_: event)
    monkeypatch.setattr(decisions, 'history', lambda _: (rows, {}, []))
    assert decisions.roll_tool_team(tmp_path, tmp_path)['status'] == 'no_previous_pick'

    # Round 21's frozen pick used one of two free transfers, so one carries over.
    pick = {'weekend': {**event, 'round': 21}, 'selected_action': decisions.PAID_ALLOWED, 'free_transfers': 2,
            'lineups': {decisions.PAID_ALLOWED: {'assets': ['AAA', 'BBB', 'CCC', 'DDD', 'FFF', 'ONE', 'TWO'],
                                                'boost': 'FFF', 'bank_left': 1.4, 'transfers_in': ['FFF'],
                                                'transfers_out': ['EEE']}}}
    monkeypatch.setattr(decisions, '_previous_tool_pick', lambda *_: pick)
    rolled = decisions.roll_tool_team(tmp_path, tmp_path)
    assert rolled['status'] == 'rolled' and rolled['free_transfers'] == 3
    assert rolled['boost'] == 'AAA'  # The held 2x driver is inactive, so the boost moves to an active one.
    saved = decisions.starting_team(tmp_path, tmp_path)['saved']['T3']
    assert saved['name'] == 'Tool team'
    assert saved['plan']['current'] == pick['lineups'][decisions.PAID_ALLOWED]['assets']
    assert saved['plan']['bank'] == 1.4
    assert decisions.roll_tool_team(tmp_path, tmp_path)['status'] == 'already_saved'


def test_sprint_card_suggests_the_keep_the_tool_team_freezes():
    lineup = lambda gain, moves=(): {'assets': ['AAA'], 'boost': 'AAA', 'transfers_in': list(moves),
                                     'transfers_out': list(moves), 'transfer_penalty': 0,
                                     'projected': {'SQ': 100 + gain}, 'gain': {'SQ': gain}}
    data = {'primary_stage': 'SQ', 'selected_action': decisions.KEEP,
            'weekend': {'season': 2026, 'round': 17, 'sprint': True},
            'lineups': {decisions.KEEP: lineup(0), decisions.FREE: lineup(12, ['BBB'])}}
    snapshot = {'plan': {'current': ['AAA']}, 'saved_at': '2026-10-09T12:00:00+00:00', 'name': 'Tool team'}
    card = decisions._team_card('T3', snapshot, data)
    assert card['suggested'] == decisions.KEEP and card['sprint_keep']
    data.update(selected_action=decisions.PAID_ALLOWED, weekend={**data['weekend'], 'sprint': False})
    card = decisions._team_card('T3', snapshot, data)
    assert card['suggested'] == decisions.FREE and not card['sprint_keep']


def test_tool_team_flags_a_missing_frozen_pick_instead_of_dropping_out(tmp_path, monkeypatch):
    now = datetime(2026, 11, 27, 12, tzinfo=timezone.utc)
    event = {'season': 2026, 'round': 22, 'event': 'Qatar Grand Prix',
             'lock': (now + timedelta(days=1)).isoformat(), 'open': True}
    monkeypatch.setattr(decisions, 'utc_now', lambda: now)
    monkeypatch.setattr(decisions, '_weekend', lambda *_: event)
    monkeypatch.setattr(decisions, '_previous_tool_pick', lambda *_: None)
    assert decisions.roll_tool_team(tmp_path, tmp_path)['status'] == 'no_previous_pick'
    folder = tmp_path / 'outputs/fantasy_decisions'
    folder.mkdir(parents=True)
    (folder / 'start.json').write_text(json.dumps({
        'record_type': 'starting_team', 'team_slot': 'T3', 'weekend': {**event, 'round': 21},
        'saved_at': (now - timedelta(days=8)).isoformat(), 'plan': {'current': ['AAA']}}))
    result = decisions.roll_tool_team(tmp_path, tmp_path)
    assert result['status'] == 'needs_review' and result['requires_review']


def test_previous_tool_pick_reads_only_earlier_verified_t3_receipts(tmp_path, monkeypatch):
    event = {'season': 2026, 'round': 22}
    folder = tmp_path / 'outputs/fantasy_decisions'
    for name, rnd, slot in [('a', 20, 'T3'), ('b', 21, 'T3'), ('c', 22, 'T3'), ('d', 21, 'T1')]:
        (folder / 'deadlines' / name).mkdir(parents=True)
        (folder / f'{name}.json').write_text(json.dumps({'plan': {'free_transfers': rnd - 19}}))
        (folder / 'deadlines' / name / f'{slot}.json').write_text(json.dumps(
            {'file': f'{name}.json', 'team_slot': slot, 'packet_sha256': name}))
    monkeypatch.setattr(decisions, 'replay_decision', lambda path: {
        'packet_sha256': path.stem, 'weekend': {'season': 2026, 'round': {'a': 20, 'b': 21, 'c': 22, 'd': 21}[path.stem]}})
    pick = decisions._previous_tool_pick(tmp_path, event)
    assert pick['weekend']['round'] == 21 and pick['free_transfers'] == 2


def test_market_board_lists_points_range_price_estimate_and_holders(tmp_path, monkeypatch):
    import numpy as np

    now = datetime(2026, 11, 27, 12, tzinfo=timezone.utc)
    event = {'season': 2026, 'round': 22, 'event': 'Qatar Grand Prix',
             'lock': (now + timedelta(days=1)).isoformat(), 'open': True}
    codes = ['AAA', 'BBB', 'CCC', 'DDD', 'EEE', 'FFF', 'ONE', 'TWO']
    rows = [{'source': 'official', 'season': '2026', 'round': '22', 'code': code, 'name': code,
             'asset_id': str(i), 'asset_type': 'driver' if i < 6 else 'constructor', 'price': str(10 + i),
             'is_active': 'true', 'points_status': 'unavailable',
             'captured_at': (now - timedelta(minutes=5)).isoformat()} for i, code in enumerate(codes)]
    monkeypatch.setattr(decisions, 'utc_now', lambda: now)
    monkeypatch.setattr(decisions, '_weekend', lambda *_: event)
    monkeypatch.setattr(decisions, 'history', lambda _: (rows, {}, []))
    draws = tmp_path / 'draws.npz'
    np.savez(draws, drivers=np.array(codes[:6]), driver_points=np.tile(np.arange(10.), (6, 1)),
             constructors=np.array(['Team One', 'Team Two']), constructor_points=np.zeros((2, 10)))

    def projections(*_args, draw_files=None, **_kwargs):
        draw_files['FP3'] = (draws, sha256(draws.read_bytes()).hexdigest())
        return ({'FP3': {'drivers': [{'code': c, 'points': p} for c, p in zip(codes[:6], [5, 25, 9, 7, 6, 4])],
                         'constructors': [{'code': 'ONE', 'team': 'Team One', 'points': 30},
                                          {'code': 'TWO', 'team': 'Team Two', 'points': 12}]}}, {})
    monkeypatch.setattr(decisions, '_projections', projections)
    decisions.starting_team(tmp_path, tmp_path, 'T2', {'current': codes[:5] + codes[6:], 'held_boost': 'BBB',
        'bank': 0, 'free_transfers': 2, 'budget': None, 'include': [], 'exclude': [], 'boost': True}, event)
    board = decisions.market_board(tmp_path, tmp_path)
    assert board['stage'] == 'FP3'
    assert [row['code'] for row in board['rows']][:2] == ['BBB', 'CCC']
    bbb = board['rows'][0]
    assert bbb['points'] == 25 and bbb['value'] == round(25 / 11, 2) and bbb['held_by'] == ['T2']
    assert bbb['range'] == [0.9, 8.1]
    assert bbb['price_change'] is None  # Too little history to fit the price model.
    assert board['rows'][-2]['code'] == 'ONE' and board['rows'][-2]['range'] == [0.0, 0.0]
