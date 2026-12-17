from datetime import datetime, timezone
import json

import pandas as pd
import pytest

from src.app_services import fantasy_decisions as decisions
from src.app_services.beta import freeze_snapshot, verified_snapshot
from src.fantasy_draws import FANTASY_DRAWS_FILE, save_fantasy_draws
from src.fantasy_seed_checks import SEED_FILE, seed_projections, load_seed_checks
from src.model_config import FANTASY_SCORING


def features():
    return pd.DataFrame(dict(Driver=list('ABCDEF'), Team=list('XXYYZZ'), grid_position=range(1,7),
                             race_pace_score=.4, performance_uncertainty=1., estimated_race_laps=55))


def test_sprint_replicates_include_grid_and_are_deterministic():
    grid = dict(zip('ABCDEF',range(6,0,-1)))
    args = (features(),42,5000,{},dict(sprint_grid=grid),FANTASY_SCORING,{})
    result = seed_projections(*args)
    assert result == seed_projections(*args)
    assert result['sprint'] and result['simulations']==500
    assert [r['seed'] for r in result['records']]==[43,44,45]
    base = seed_projections(features(),42,5000,{},None,FANTASY_SCORING,{})
    assert result['records'][0]['drivers'] != base['records'][0]['drivers']


def test_frozen_seed_diagnostic_is_saved_and_does_not_change_action(tmp_path,monkeypatch):
    now = datetime(2026,10,3,7,45,tzinfo=timezone.utc)
    context = dict(year=2026,round=16,event='Example',session='FP3',
                   race_start_utc='2026-10-04T10:00:00Z',data_cutoff_utc='2026-10-03T07:00:00Z',
                   session_evidence={'FP3':'completed_session_data'})
    event = dict(season=2026,round=16,event='Example',lock='2026-10-03T08:00:00Z',open=True,sprint=False)
    folder = tmp_path/'test'
    folder.mkdir()
    (folder/'forecast_config.json').write_text(json.dumps(dict(run=dict(random_seed=42,n_sims=5000))))
    df = features()
    df['avg_fantasy_points'] = [6,5,4,3,2,1]
    df.to_csv(folder/'simulation_summary.csv',index=False)
    (folder/'fantasy_constructor_summary.csv').write_text('Team,avg_constructor_points\nX,10\nY,9\nZ,8\n')
    checks = seed_projections(features(),42,5000,{},None,FANTASY_SCORING,{})
    (folder/SEED_FILE).write_text(json.dumps(checks))
    save_fantasy_draws(folder/FANTASY_DRAWS_FILE,
        df.assign(sim_id=0,fantasy_points=df.avg_fantasy_points),
        pd.DataFrame(dict(Team=list('XYZ'),sim_id=0,constructor_fantasy_points=[10,9,8])))
    manifest = freeze_snapshot(folder,context,now=now)
    assert SEED_FILE in verified_snapshot(folder)['files']
    run = dict(context=context,category='prospective',created_at=manifest['created_at_utc'],
               job_id='test',frozen_dir=str(folder/'frozen'),output_dir=str(folder))
    market = [dict(source='official',season='2026',round='16',event='Example',code=c,
                   asset_id=str(i),name=c,asset_type='driver' if i<6 else 'constructor',price='10',
                   source_url='quote',is_active='true',points_status='unavailable',captured_at=now.isoformat())
              for i,c in enumerate('ABCDEFXYZ')]
    monkeypatch.setattr(decisions,'utc_now',lambda:now)
    monkeypatch.setattr(decisions,'_weekend',lambda *_:event)
    monkeypatch.setattr(decisions,'history',lambda _:(market,{},[]))
    monkeypatch.setattr(decisions,'forecast_feed',lambda *_:{'runs':[run]})
    plan = dict(current=[],boost=True,include=[],exclude=[],budget=100,bank=0,free_transfers=0,held_boost='')
    data = decisions.comparison(tmp_path,tmp_path,plan)
    assert data['stability']['seeds']==[43,44,45]
    held = dict(plan, current=list('BCDEFXY'), held_boost='B', free_transfers=0)
    advice = decisions.comparison(tmp_path, tmp_path, held)
    gains = advice['stability']['move_gains']
    assert gains[decisions.FREE] == [0, 0, 0]
    assert len(gains[decisions.PAID_ALLOWED]) == 3
    assert 'move_gains' not in data['stability']
    assert data['lineups'][decisions.DRAFT]['boost']=='A'
    saved = decisions.comparison(tmp_path,tmp_path,plan,data['save_token'])
    assert saved['save_status']=='saved'
    path, = (tmp_path/'outputs/fantasy_decisions').glob('comparison-*.json')
    assert decisions.replay_decision(path)['stability']==data['stability']
    file = folder/'frozen'/SEED_FILE
    file.write_text('{}')
    with pytest.raises(ValueError,match='checksum'):
        load_seed_checks(file,manifest['files'][SEED_FILE],data['projections']['FP3'])
    assert decisions.comparison(tmp_path,tmp_path,plan)['stability']['method']=='unavailable'


def test_each_move_repriced_with_same_boost_and_fee_against_keep():
    def pool(b):
        return dict(drivers=[dict(code='A', points=10), dict(code='B', points=b)],
                    constructors=[dict(code='X', points=20), dict(code='Y', points=32)])
    held = dict(assets=['A','B','X'], boost='A', transfer_penalty=0)
    moves = {decisions.KEEP:held, decisions.BOOST_ONLY:{**held, 'boost':'B'},
             decisions.PAID_ALLOWED:dict(assets=['A','B','Y'], boost='B', transfer_penalty=-10)}
    assert decisions._seed_gains({44:pool(6),43:pool(13)}, moves, 2) == {
        decisions.BOOST_ONLY:[3,-4], decisions.PAID_ALLOWED:[5,-2]}
