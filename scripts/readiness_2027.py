"""Offline 2027 opener audit. No task, network, capture or account writes."""
import argparse
from datetime import date, timedelta
import json
from pathlib import Path
import subprocess

from scripts.forecast_runtime import fingerprint, verify
from src.app_services.fantasy_decisions import _starting_snapshots, _projections, _weekend
from src.fantasy_market import (archive_root, history, instant, official_weekends,
                                fantasy_lock_session, utc_now, number)
from src.fantasy_team import team_key
from src.model_config import FANTASY_SCORING

YEAR = 2027


def task_status():
    command = """$ErrorActionPreference='Stop'
    $t=Get-ScheduledTask -TaskName 'F1 Sim - Session Forecast'
    [pscustomobject]@{state=[string]$t.State;directory=$t.Actions.WorkingDirectory;
    protected=($t.Actions.Count -eq 1 -and $t.Actions.Arguments -match 'scripts.forecast_runtime.+run')} |
    ConvertTo-Json -Compress"""
    try:
        data = json.loads(subprocess.check_output(['powershell.exe','-NoProfile','-Command', command],
                                                  text=True, timeout=30, stderr=subprocess.DEVNULL))
        folder = Path(data['directory']).resolve()
        if not folder.is_relative_to(Path.cwd().parent/'f1-sim-runtimes'):
            return dict(state=data['state'], verified=False)
        return dict(state=data['state'], protected=data['protected'], **runtime_status(folder))
    except (OSError, subprocess.SubprocessError, TypeError, ValueError):
        return dict(state='unknown', verified=False)


def runtime_status(folder):
    try:
        manifest = verify(folder)
        files = manifest['files']
        return dict(version=folder.name, verified=True, manifest=fingerprint(folder/'forecast-runtime.json'),
                    timetable='src/data_sources/f1_timetable.py' in files,
                    prelock='scripts/fantasy_prelock.py' in files,
                    same_scoring_source=files.get('src/model_config.py') == fingerprint(Path('src/model_config.py')))
    except (KeyError, ValueError, OSError, ImportError) as error:
        return dict(version=folder.name, verified=False, issue=type(error).__name__)


def entrant(name):
    # The published lineup uses Red Bull, the archived game uses Red Bull Racing.
    key = team_key(name)
    return 'redbull' if key == 'redbullracing' else key


def market_check(rows, event, teams, now):
    quotes = [r for r in rows if r['source']=='official' and str(r['season'])==str(YEAR)
              and str(r['round'])=='1' and r['event']==event and r['is_active'].lower() in ('true','1')
              and r['points_status']=='unavailable' and instant(r['captured_at'])
              and instant(r['captured_at']) <= now]
    stamp = max((instant(r['captured_at']) for r in quotes), default=None)
    quote = [a for a in quotes if instant(a['captured_at']) == stamp]
    drivers = {c:entrant(team) for team,codes in teams.items() for c in codes}
    seen = {a['code']:entrant(a['team']) for a in quote if a['asset_type']=='driver'}
    constructors = {entrant(a['name']) for a in quote if a['asset_type']=='constructor'}
    roster = bool(drivers and seen==drivers and constructors=={entrant(t) for t in teams}
                  and len(quote)==len(drivers)+len(teams)
                  and len({a['asset_id'] for a in quote})==len(quote)
                  and len({a['code'] for a in quote})==len(quote))
    return dict(active=len(quote), roster_match=roster,
                prices_valid=roster and all((number(a['price']) or 0)>0 for a in quote),
                captured=stamp.isoformat() if stamp else None,
                fresh=bool(stamp and now-stamp<timedelta(minutes=5))), quote


def calendar_check(schedule, reference):
    groups = official_weekends(schedule)
    conflicts = []
    for item in reference:
        sessions = groups.get((YEAR,item['round']), [])
        races = [s for s in sessions if s['SessionType']=='Race']
        sprint = any(s['SessionType'].startswith('Sprint') for s in sessions)
        start = instant(races[0]['SessionStartDateISO8601']) if len(races)==1 else None
        if (len(races)!=1 or races[0]['MeetingName']!=item['event'] or sprint!=item['sprint']
                or not start or abs((start.date()-date.fromisoformat(item['end'])).days)>1):
            conflicts.append(item['round'])
    lock = fantasy_lock_session(YEAR, groups.get((YEAR,1), []))
    if lock and 1 not in conflicts:
        when = instant(lock['SessionStartDateISO8601'])
        race = next(s for s in groups[YEAR,1] if s['SessionType']=='Race')
        if not when or not timedelta(0)<instant(race['SessionStartDateISO8601'])-when<timedelta(days=4):
            lock = None
    return dict(fantasy_rounds=sum(k[0]==YEAR for k in groups), mismatched_rounds=conflicts,
                opener_lock=lock['SessionStartDateISO8601'] if lock and 1 not in conflicts else None)


def audit(root, local, candidate=None):
    now = utc_now()
    ref = root/'data/season_reference/2027.json'
    source = json.loads(ref.read_text(encoding='utf8'))
    rounds, teams = source['rounds'], source['teams']
    if (source['season']!=YEAR or [r['round'] for r in rounds]!=list(range(1,25))
            or len(teams)!=11 or any(len(pair)!=2 for pair in teams.values())
            or len({code for pair in teams.values() for code in pair})!=22):
        raise ValueError('Review the 2027 calendar or entry reference.')
    schedule = archive_root(root)/'schedules/2027.json'
    calendar = calendar_check(json.loads(schedule.read_text(encoding='utf8')) if schedule.exists()
                              else {'Data':{'Value':[]}}, rounds)
    rows, index, _ = history(root)
    event_name = rounds[0]['event']
    market, quote = market_check(rows, event_name, teams, now)
    meta = index.get('captures',{}).get('official_2027_1',{})
    event = _weekend(root, now)
    match = bool(event and event['season']==YEAR and event['event']==event_name and event['round']==1
                 and event['open'] and instant(event['lock'])==instant(calendar['opener_lock']))
    lock = instant(calendar['opener_lock'])
    plans = _starting_snapshots(local, event, now) if match else {}
    forecasts = {}
    if match and market['prices_valid']:
        forecasts, _ = _projections(local,root,event,quote,now)
    task = task_status()
    checks = dict(
        scoring_season_matches=FANTASY_SCORING['season']==YEAR,
        fantasy_calendar_matches=calendar['fantasy_rounds']==len(rounds) and not calendar['mismatched_rounds'],
        lock_open=match,
        schedule_bound_to_capture=bool(schedule.exists() and fingerprint(schedule)==meta.get('schedule_sha256')
                                      and instant(meta.get('captured_at'))==instant(market['captured'])),
        entrants=market['roster_match'], prices=market['prices_valid'], recent_quote=market['fresh'],
        saved_team=bool(plans), eligible_forecast=bool(forecasts),
        final_capture_window=bool(match and lock-timedelta(minutes=20)<=now<=lock-timedelta(minutes=15)),
        routed_runtime_verified=task['verified'] and task.get('protected',False),
        routed_timetable_present=task.get('timetable',False), routed_prelock_present=task.get('prelock',False))
    return dict(checked_at=now.isoformat(), activated=False, automatic_approval=False,
                scoring_year=FANTASY_SCORING['season'], reference_sha256=fingerprint(ref),
                reference=dict(rounds=len(rounds), sprints=sum(r['sprint'] for r in rounds), drivers=22,
                               teams=len(teams), opener=rounds[0]),
                calendar=calendar, market=market, saved_slots=len(plans), forecast_stages=sorted(forecasts),
                task=task, candidate=runtime_status(candidate) if candidate else None,
                checks=checks, outstanding=[k for k,v in checks.items() if not v])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--local', type=Path, default=Path.cwd())
    parser.add_argument('--candidate', type=Path)
    args = parser.parse_args()
    report = audit(Path.cwd(), args.local, args.candidate)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf8') as f:
        json.dump(report,f,indent=2)
    print(json.dumps(report,indent=2))
