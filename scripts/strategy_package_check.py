"""Check the packaged Strategy Centre against synthetic local data in an isolated workspace."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time
from urllib.request import Request, urlopen
from uuid import uuid4

import pandas as pd

from src.app_services.beta import freeze_snapshot
from src.fantasy_season_policy import CHIPS
from src.model_config import FANTASY_SCORING


def fixture(root):
    now = datetime.now(timezone.utc)
    season = FANTASY_SCORING['season']
    market = root / 'data/fantasy_market'
    (market / 'schedules').mkdir(parents=True)
    (root / 'config').mkdir()
    (root / 'config/app_settings.json').write_text(json.dumps({'pc_workspace': str(root)}))
    sessions = [dict(Season=season, GamedayId=n, MeetingName=f'Fixture {n}', SessionType=kind,
                     SessionStartDateISO8601=(now + timedelta(days=7*(n-2), hours=h)).isoformat())
                for n in (2, 3, 4) for kind, h in [('Qualifying', 1), ('Race', 24)]]
    (market / f'schedules/{season}.json').write_text(json.dumps({'Data':{'Value':sessions}}))
    codes = list('ABCDEFXYZ')
    quote = [dict(source='official', season=season, round=2, event='Fixture 2', code=c, name=c,
                  asset_type='driver' if i<6 else 'constructor', price=10, asset_id=i, source_url='fixture',
                  points_status='unavailable', is_active='true', captured_at=now.isoformat())
             for i,c in enumerate(codes)]
    pd.DataFrame(quote).to_csv(market/'rows.csv', index=False)
    capture = dict(folder='.', rows_sha256=hashlib.sha256((market/'rows.csv').read_bytes()).hexdigest())
    (market / 'index.json').write_text(json.dumps({'captures':{f'official_{season}_2':capture}}))
    run = root / 'outputs/app_runs/synthetic'
    run.mkdir(parents=True)
    (run/'job.json').write_text(json.dumps(dict(id='synthetic', kind='forecast', status='completed')))
    pd.DataFrame(dict(Driver=codes[:6], Team=list('XXYYZZ'), avg_fantasy_points=range(1,7))).to_csv(
        run/'simulation_summary.csv', index=False)
    pd.DataFrame(dict(Team=codes[6:], avg_constructor_points=[10,11,12])).to_csv(
        run/'fantasy_constructor_summary.csv', index=False)
    freeze_snapshot(run, dict(year=season, round=2, event='Fixture 2', session='FP3',
                              session_evidence={'FP3':'completed_session_data'}, data_cutoff_utc=now.isoformat(),
                              race_start_utc=sessions[1]['SessionStartDateISO8601']), now=now)
    return dict(current=list('ABCDEXY'), held_boost='A', boost=True, bank=0, free_transfers=2)


def origin(process):
    for _ in range(30):
        if process.poll() is not None:
            raise RuntimeError('Package exited before startup')
        port = subprocess.run(['powershell.exe', '-NoProfile', '-Command',
            f'Get-NetTCPConnection -State Listen -LocalAddress 127.0.0.1 -OwningProcess {process.pid} '
            '-ErrorAction SilentlyContinue | Select-Object -ExpandProperty LocalPort'],
            text=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW).stdout.strip()
        if port.isdecimal():
            return f'http://127.0.0.1:{port}'
        time.sleep(.5)
    raise TimeoutError('No loopback listener for package')


def check(exe):
    target = Path('outputs/beta_acceptance').resolve() / f'strategy-{uuid4().hex[:10]}'
    workspace = target/'workspace'
    plan = fixture(workspace)
    print(target, flush=True)
    process = subprocess.Popen([str(exe), '--workspace', str(workspace), '--browser', '--no-open'],
                               cwd=workspace, creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        url = origin(process)
        bridge = urlopen(url+'/bridge.js', timeout=10).read().decode()
        token = re.search(r"""'X-F1-Token':"([^"]+)" """.strip(), bridge).group(1)
        def post(method, args):
            request = Request(url+'/api/'+method, data=json.dumps(args).encode(),
                              headers={'X-F1-Token':token, 'Content-Type':'application/json', 'Origin':url})
            return json.load(urlopen(request, timeout=30))
        def call(used, mode='example', settings=plan, model='baseline'):
            return post('fantasy_strategy', [settings, used, mode, model])
        audit = post('fantasy_readiness', [])
        assert audit['season'] == 2027 and audit['rounds'] == 24 and audit['checks']
        assert b'fantasyStrategyExample' in urlopen(url, timeout=10).read()
        review = post('validation_2027', [])
        assert len(review['sections']) == 3 and review['sections'][-1]['rows'][0]['value'] == 'Hold'
        assert b'validation2027Refresh' in urlopen(url, timeout=10).read()
        broken = workspace/'outputs/race_shadow_2027/invalid'
        broken.mkdir(parents=True)
        (broken/'suite.json').write_text('{}')
        damaged = post('validation_2027', [])
        assert damaged['sections'][0]['rows'][0]['value'] == 'Review required'
        example = call([])
        assert example['example'] and len(example['steps']) == 3 and len(example['prices']) == 33
        assert len(example['chips']) == 6 and sum(a['available'] for a in example['chips']) == 5
        assert not any(row['chip'] for row in call(list(CHIPS))['calendar'])
        direct = call([], model='direct')
        assert direct['model'] == 'direct' and direct['alternatives'] != example['alternatives']
        assert len(direct['calendar']) == len(example['calendar']) == 6
        research = post('fantasy_research', [])
        assert len(research['sections']) >= 4 and all(s['rows'] for s in research['sections'])
        assert b'fantasyResearchToggle' in urlopen(url, timeout=10).read()
        experiments = {}
        for model in ('direct', 'hybrid', 'form'):
            report = direct if model == 'direct' else call([], model=model)
            assert report['model'] == model and 'vs Keep' in report['confidence']
            assert len(report['steps']) == 3 and len(report['calendar']) == 6
            assert not call([], 'current', model=model)['ready']
            experiments[model] = report
        assert len({r['alternatives'][0]['points'] for r in experiments.values()}) == 3
        current = call([], 'current')
        assert current['ready'] and current['job_id']=='synthetic' and not current['example'], current
        assert len(current['steps']) == 3 and current['stage']=='FP3'
        assert not call([], 'current', dict(plan, include=['A']))['ready']
        assert not (workspace/'outputs/fantasy_decisions').exists()
        result = dict(passed=True, executable=str(exe), sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),
                      example=example, experiments=experiments, readiness=audit, research=research, validation=review,
                      synthetic_current=current, all_spent=True, locked_assets_rejected=True,
                      clean_machine=False, no_team_saved=True)
        (target/'strategy.json').write_text(json.dumps(result, indent=2), encoding='utf8')
        print('Strategy Centre checks passed')
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=15)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('executable', type=Path)
    check(parser.parse_args().executable.resolve(strict=True))
