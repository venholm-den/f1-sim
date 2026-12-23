import json
from datetime import datetime, timezone, timedelta

import pytest

from scripts import fantasy_shadow_2027 as shadow


def test_pending_rules_create_no_capture(tmp_path, monkeypatch):
    monkeypatch.setitem(shadow.decisions.FANTASY_SCORING, 'season', 2026)
    assert shadow.tick(tmp_path, tmp_path, tmp_path/'store')['status'] == 'rules_pending'
    assert not list(tmp_path.iterdir())


def test_write_once_checksum(tmp_path):
    path = tmp_path/'capture.json'
    shadow.publish(path, {'test': 1})
    with pytest.raises(FileExistsError):
        shadow.publish(path, {'test': 2})
    assert shadow.checked(path) == {'test': 1}
    data = json.loads(path.read_text())
    data['test'] = 9
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match='Changed'):
        shadow.checked(path)


def test_complete_result_required_no_mixed_snapshots(tmp_path, monkeypatch):
    now = datetime(2027, 3, 14, 19, tzinfo=timezone.utc)
    monkeypatch.setattr(shadow, 'utc_now', lambda:now)
    path = tmp_path/'R01-T1.json'
    event = dict(season=2027, round=1, event='Bahrain', lock=(now-timedelta(days=1)).isoformat())
    quote = [dict(code=c, asset_type='driver', asset_id=c) for c in 'AB']
    picks = {name:dict(assets=[c], boost=c, transfer_penalty=0) for name,c in [('Keep','A'),('Consensus','B')]}
    shadow.publish(path, dict(weekend=event, slot='T1', stage='FP1', quote=quote, lineups=picks, multiplier=2))
    rows = [dict(a, source='official', season=2027, round=1, event='Bahrain', actual_points=i+2,
                 points_status='completed', captured_at=(now-timedelta(minutes=i)).isoformat())
            for i,a in enumerate(quote)]
    assert shadow.settle(path, rows) is None
    rows[1]['captured_at'] = now.isoformat()
    score = shadow.settle(path, rows)
    assert score['scores']['Consensus']['gain'] == 2
    assert shadow.settle(path, []) == score


def test_no_target_or_late_history_in_form(tmp_path):
    schedule = shadow.archive_root(tmp_path)/'schedules'
    schedule.mkdir(parents=True)
    race = dict(MeetingName='Test', Season=2027, GamedayId=2, SessionType='Race')
    (schedule/'2027.json').write_text(json.dumps({'Data':{'Value':[race]}}))
    now = datetime(2027, 3, 15, tzinfo=timezone.utc)
    plan = dict(current=list('ABCDEGH'), bank=0, free_transfers=2, held_boost='A', include=[], exclude=[])
    pool = dict(drivers=[dict(code=c, price=10, points=i) for i,c in enumerate('ABCDEF')],
                constructors=[dict(code=c, price=10, points=i) for i,c in enumerate('GHI')])
    quote = [dict(a, asset_type=kind[:-1]) for kind in pool for a in pool[kind]]
    packet = dict(weekend=dict(season=2027, round=2, event='Test', sprint=False), plan=plan,
                  primary_stage='FP3', projections={'FP3':pool}, quote=quote,
                  lineups={'Keep':dict(assets=plan['current'], boost='A', transfer_penalty=0)},
                  selected_action='Keep', team_rules=shadow.decisions.FANTASY_SCORING['team'],
                  starting_team={'status':'saved'}, multiplier=2)
    row = dict(source='f1fantasytools', season=2027, round=1, event='Past', captured_at=now.isoformat(),
               actual_points=99, sprint_points=None, price=10, asset_type='driver', code='F',
               points_status='completed', is_active='true')
    expected = shadow.proposals(tmp_path, [row], packet, now)
    assert expected['prior_rows'] == 1
    rows = [row, dict(row, round=2), dict(row, captured_at=(now+timedelta(hours=1)).isoformat())]
    assert shadow.proposals(tmp_path, rows, packet, now) == expected
