from datetime import datetime, timezone

from scripts.readiness_2027 import calendar_check, market_check, runtime_status


def test_calendar_does_not_infer_sprint_lock_from_race_calendar():
    ref = [dict(round=1, event='Fixture', sprint=True, end='2027-03-14')]
    rows = [dict(Season=2027, GamedayId=1, MeetingName='Fixture', SessionType=s,
                 SessionStartDateISO8601=f'2027-03-{day}T15:00:00Z') for s,day in [('Sprint',13),('Race',14)]]
    calendar = dict(Data=dict(Value=rows))
    result = calendar_check(calendar, ref)
    assert not result['mismatched_rounds'] and result['opener_lock'] is None
    rows[1]['SessionStartDateISO8601'] = '2027-04-14T15:00:00Z'
    assert calendar_check(calendar, ref)['mismatched_rounds']==[1]


def test_quote_age_roster_and_identity():
    now = datetime(2027,3,13,10,tzinfo=timezone.utc)
    teams = {'Test':['A','B']}
    rows = [dict(source='official', season=2027, round=1, event='Fixture', asset_type=kind,
                 asset_id=i, code=c, name='Test', team='Test', price=10, is_active='true',
                 points_status='unavailable', captured_at=now.isoformat())
            for i,(kind,c) in enumerate([('driver','A'),('driver','B'),('constructor','T')])]
    def check():
        return market_check(rows,'Fixture',teams,now)[0]
    assert check()['prices_valid'] and check()['fresh']
    rows[0]['price']=0
    assert not check()['prices_valid']
    rows[0]['team']='Other'
    assert not check()['roster_match']
    rows[0]['team']='Test'
    rows[0]['asset_id']=2
    assert not check()['roster_match']
    for r in rows:
        r['captured_at']='2027-03-13T09:55:00Z'
    assert not check()['fresh']
    rows[0]['captured_at']='2027-03-13T10:01:00Z'
    assert check()['active']==2


def test_missing_runtime_is_reported_without_writes(tmp_path):
    assert not runtime_status(tmp_path)['verified']
    assert not list(tmp_path.iterdir())


def test_red_bull_entry_names_do_not_match_sister_team():
    from scripts.readiness_2027 import entrant
    assert entrant('Red Bull Racing') == entrant('Red Bull')
    assert entrant('Racing Bulls') != entrant('Red Bull')
