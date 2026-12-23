import hashlib
import json
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from src.app_services import fantasy_strategy as service
from src.fantasy import add_constructor_fantasy_points, add_simulated_fantasy_points
from src.fantasy_draws import save_fantasy_draws


def test_example_is_separate_and_checks_inventory(tmp_path):
    result = service.strategy(tmp_path, tmp_path, {}, [], 'example')
    assert result['example'] and len(result['steps']) == 3
    assert len(result['prices']) == 33
    assert {c['chip'] for c in result['chips'] if not c['available']} == {'final_fix'}
    json.dumps(result, allow_nan=False)
    spent = service.strategy(tmp_path, tmp_path, {}, list(service.CHIPS), 'example')
    assert not spent['recommended'] and spent['steps'] == result['steps']
    assert not service.strategy(tmp_path, tmp_path, {}, ['bad'], 'example')['ready']
    assert not list(tmp_path.iterdir())


def test_current_evidence_and_expiry(tmp_path, monkeypatch):
    example = json.loads(service.EXAMPLE.read_text())
    plan = dict(example['plan'], boost=True)
    now = datetime(2026, 10, 24, tzinfo=timezone.utc)
    event = dict(season=2026, round=18, event=example['weeks'][0]['event'], sprint=False,
                 lock=(now + timedelta(hours=1)).isoformat())
    schedule = service.archive_root(tmp_path) / 'schedules'
    schedule.mkdir(parents=True)
    races = [dict(Season=2026, GamedayId=w['round'], SessionType='Race', MeetingName=w['event'])
             for w in example['weeks']]
    (schedule / '2026.json').write_text(json.dumps({'Data':{'Value':races}}))
    data = dict(weekend=event, primary_stage='FP3', quote_time=now.isoformat(), lineups={'Keep':{}},
                projections={'FP3': dict(example['weeks'][0], job_id='source')})
    monkeypatch.setattr(service, '_decision', lambda *args, **kwargs: data)
    monkeypatch.setattr(service, 'utc_now', lambda: now)
    result = service.strategy(tmp_path, tmp_path, plan, [], 'current')
    assert result['job_id'] == 'source' and result['example'] is False
    assert len(result['steps']) == 3 and 'No form history' in result['confidence']
    assert not service.strategy(tmp_path, tmp_path, dict(plan, include=['VER']), [], 'current')['ready']
    data['quote_time'] = (now - timedelta(hours=7)).isoformat()
    assert not service.strategy(tmp_path, tmp_path, plan, [], 'current')['ready']


def test_chip_draw_archive_preserves_sprint_categories_and_checks_digest(tmp_path):
    draws = pd.DataFrame(dict(Driver=['A','B'], Team=['X','X'], sim_id=[0,0],
                              grid_position=[1,2], finish_position=[2,1], positions_gained=[-1,1],
                              sprint_position=[2,1], sprint_positions_gained=[-1,1]))
    scored = add_simulated_fantasy_points(draws)
    teams = add_constructor_fantasy_points(scored)
    path = tmp_path / 'test.npz'
    save_fantasy_draws(path, scored, teams)
    pool = dict(drivers=[dict(code=r.Driver, points=r.fantasy_points) for r in scored.itertuples()],
                constructors=[dict(code='XC', team='X', points=teams.constructor_fantasy_points.iloc[0])])
    matrix, clipped = service._evidence((path, hashlib.sha256(path.read_bytes()).hexdigest()), pool)
    assert clipped['A'] == matrix['A'][0] + 2
    assert clipped['XC'] == pool['constructors'][0]['points']
    with pytest.raises(ValueError, match='changed'):
        service._evidence((path, 'wrong'), pool)
