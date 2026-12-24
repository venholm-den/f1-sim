"""Race weekend rehearsal for the Fantasy deadline, tool team (T3) and Discord alerts.

Replays 2026 rounds 17 (Singapore, Sprint), 18 (USA) and 19 (Mexico) in a fresh
workspace on a simulated clock. Nothing touches the real teams, archives or Discord:
the official feed is served from archived captures and Discord posts are recorded.

usage: python scripts/fantasy_weekend_rehearsal.py <repo> <fresh workspace> [--hourly-only] [--rounds 18,19]
"""
from __future__ import annotations

import copy
import csv
import glob
import json
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
WS = Path(sys.argv[2]).resolve()
HOURLY_ONLY = '--hourly-only' in sys.argv
ROUNDS = [int(x) for x in (sys.argv[sys.argv.index('--rounds') + 1].split(',') if '--rounds' in sys.argv else '17,18,19'.split(','))]
sys.path.insert(0, str(REPO))

import numpy as np
import pandas as pd
import requests

import src.fantasy_market as market
import src.app_services.fantasy_decisions as decisions
import src.app_services.fantasy_alerts as alerts
from src.app_services.beta import freeze_snapshot
from src.fantasy_draws import save_fantasy_draws
from src.sprint import SQ_GRID_SOURCE, SPRINT_GRID_FILE
from scripts.fantasy_prelock import deadline_tick, poll

UTC = timezone.utc
SRC_MARKET = REPO / 'data/fantasy_market'
assert not WS.exists(), 'Use a fresh workspace.'
(WS / 'outputs/app_runs').mkdir(parents=True)
LOG = []

# ---- Network guard: nothing may leave this machine. ----
def _blocked(*_a, **_k):
    raise RuntimeError('Network blocked in rehearsal')
requests.Session.get = requests.Session.post = requests.Session.request = _blocked
requests.get = requests.post = _blocked

# ---- Simulated clock ----
CLOCK = {'now': None}
def now():
    return CLOCK['now']
market.utc_now = now
decisions.utc_now = now
alerts.utc_now = now

# ---- Fake official feed from archived captures ----
BASE_SCHEDULE = json.loads((SRC_MARKET / 'schedules/2026.json').read_text(encoding='utf-8'))
WEEKENDS = market.official_weekends(BASE_SCHEDULE)
RACE_START = {r: market.instant(next(s for s in rows if s['SessionType'] == 'Race')['SessionStartDateISO8601'])
              for (y, r), rows in WEEKENDS.items() if y == 2026}
CAPTURES = {}
for manifest in glob.glob(str(SRC_MARKET / 'captures/*_official_2026_*/manifest.json')):
    m = json.loads(Path(manifest).read_text(encoding='utf-8'))
    CAPTURES.setdefault(int(m['key'].split('_')[2]), []).append((market.instant(m['captured_at']), Path(manifest).parent / 'raw.json'))
for items in CAPTURES.values():
    items.sort()
SIMULATED = []

def fake_schedule():
    t = now()
    current = min(r for r, start in RACE_START.items() if start + timedelta(hours=6) > t)
    payload = copy.deepcopy(BASE_SCHEDULE)
    for row in payload['Data']['Value']:
        r = int(row['GamedayId'])
        start = market.instant(row['SessionStartDateISO8601'])
        row['GDIsCurrent'] = 1 if r == current else 0
        if RACE_START[r] + timedelta(hours=3) <= t:
            row['GDStatus'] = 4
        elif start <= t:
            row['GDStatus'] = 3
        else:
            row['GDStatus'] = 1
    return payload

def fake_fetch(url):
    if url.endswith('/feeds/schedule/raceday_en.json'):
        return fake_schedule()
    rnd = int(url.rsplit('/', 1)[1].split('_')[0])
    items = CAPTURES[rnd]
    earlier = [path for stamp, path in items if stamp <= now()]
    if earlier:
        path = earlier[-1]
    else:
        path = items[0][1]  # No real capture yet: reuse the first later one (simulated quote).
        SIMULATED.append({'round': rnd, 'at': now().isoformat(), 'used_capture': path.parent.name})
    return json.loads(path.read_text(encoding='utf-8'))

real_collect = market.collect
def fake_collect(workspace, years=None, **kwargs):
    kwargs.pop('fetch', None)
    return real_collect(workspace, years, fetch=fake_fetch, **kwargs)
market.collect = fake_collect

# ---- Fake Discord ----
POSTS = []
def fake_post(url, content, files, username=None, embeds=None, **_):
    assert 'rehearsal' in url
    POSTS.append({'at': now().isoformat(), 'content': content, 'embeds': embeds})
    return {'ok': True, 'status': 204}
alerts.post_files_to_discord = fake_post
WEBHOOK = 'https://discord.com/api/webhooks/0/rehearsal-not-real'
import os
os.environ['FANTASY_DISCORD_WEBHOOK_URL'] = WEBHOOK  # The poller reads it from the environment.

# ---- Forecasts: copy real prospective runs; build a synthetic Singapore SQ run ----
from src.app_services.automation_feed import forecast_feed
EVENTS = {17: 'Singapore Grand Prix', 18: 'United States Grand Prix', 19: 'Mexico City Grand Prix',
          20: 'São Paulo Grand Prix'}
for run in forecast_feed(REPO, '')['runs']:
    c = run['context']
    if c['year'] == 2026 and c['event'] in [EVENTS[r] for r in ROUNDS if r != 17] and run['category'] == 'prospective':
        shutil.copytree(run['id'], WS / 'outputs/app_runs' / Path(run['id']).name)

def synthetic_sprint():
    real = REPO / 'outputs/app_runs/20261009T150245Z_a65e977b'
    created = datetime(2026, 10, 9, 15, 3, 8, tzinfo=UTC)
    cutoff = created - timedelta(minutes=3)
    folder = WS / 'outputs/app_runs/20261009T150245Z_rehearsal'
    folder.mkdir()
    drivers = pd.read_csv(real / 'frozen/simulation_summary.csv')
    # Synthetic Sprint points: about 8 for a P1-level finisher, nothing outside the top eight.
    sprint = (9 - drivers.avg_finish).clip(lower=0).round(3)
    drivers['avg_sprint_fantasy_points'] = sprint
    drivers['avg_fantasy_points'] = drivers.avg_fantasy_points + sprint
    drivers.to_csv(folder / 'simulation_summary.csv', index=False)
    teams = drivers.groupby('Team').avg_fantasy_points.sum().mul(0.6).add(5).round(3).rename('avg_constructor_points').reset_index()
    teams.to_csv(folder / 'fantasy_constructor_summary.csv', index=False)
    rng = np.random.default_rng(20261223)
    sims = 2000
    long_d = pd.DataFrame([{'Driver': d, 'sim_id': i, 'fantasy_points': float(v)}
                           for d, mu in zip(drivers.Driver, drivers.avg_fantasy_points)
                           for i, v in enumerate(rng.normal(mu, 9, sims) - rng.normal(0, 9, sims).mean())])
    long_d['fantasy_points'] = long_d.groupby('Driver').fantasy_points.transform(lambda s: s - s.mean()) + \
        long_d.Driver.map(dict(zip(drivers.Driver, drivers.avg_fantasy_points)))
    long_t = pd.DataFrame([{'Team': t, 'sim_id': i, 'constructor_fantasy_points': float(v)}
                           for t, mu in zip(teams.Team, teams.avg_constructor_points)
                           for i, v in enumerate(rng.normal(mu, 12, sims))])
    long_t['constructor_fantasy_points'] = long_t.groupby('Team').constructor_fantasy_points.transform(lambda s: s - s.mean()) + \
        long_t.Team.map(dict(zip(teams.Team, teams.avg_constructor_points)))
    save_fantasy_draws(folder / 'fantasy_draws.npz', long_d, long_t)
    order = drivers.sort_values('avg_grid' if 'avg_grid' in drivers else 'avg_finish').Driver
    (folder / SPRINT_GRID_FILE).write_text(json.dumps({
        'requested_session': 'SQ', 'grand_prix_session': 'FP1', 'source': SQ_GRID_SOURCE,
        'classification_completed_at_utc': cutoff.isoformat(), 'feature_cutoff_utc': cutoff.isoformat(),
        'fallback_reason': None, 'positions': {code: i for i, code in enumerate(order, 1)}}))
    context = {'year': 2026, 'round': 17, 'event': EVENTS[17], 'session': 'SQ',
               'session_evidence': {'FP1': 'completed_session_data', 'SQ': 'completed_session_data'},
               'race_start_utc': RACE_START[17].isoformat(), 'data_cutoff_utc': cutoff.isoformat()}
    freeze_snapshot(folder, context, now=created)
    (folder / 'source').mkdir()
    (folder / 'job.json').write_text(json.dumps({'id': folder.name, 'kind': 'forecast', 'status': 'completed'}))

if 17 in ROUNDS:
    synthetic_sprint()

# ---- Kyle's hand-saved teams ----
HAND = {
    'T1': {'current': ['PIA', 'VER', 'GAS', 'OCO', 'LIN', 'RBS', 'CAD'], 'held_boost': 'VER', 'bank': 0.0, 'free_transfers': 2},
    'T2': {'current': ['RUS', 'NOR', 'HAD', 'LAW', 'SAI', 'AST', 'CAD'], 'held_boost': 'RUS', 'bank': 4.7, 'free_transfers': 3},
    'T3': {'current': ['HAM', 'LEC', 'ANT', 'BOR', 'ALB', 'AST', 'CAD'], 'held_boost': 'ANT', 'bank': 4.0, 'free_transfers': 2},
}

def save_hand(slot, plan):
    event = decisions._weekend(WS, now())
    full = {**plan, 'budget': None, 'include': [], 'exclude': [], 'boost': True}
    try:
        decisions.starting_team(WS, WS, slot, full, event)
        LOG.append({'at': now().isoformat(), 'action': f'Kyle saves {slot}', 'round': event['round'], 'plan': plan})
    except ValueError as exc:
        LOG.append({'at': now().isoformat(), 'action': f'Kyle save {slot} refused', 'error': str(exc)})

def tick(kind):
    before = len(POSTS)
    if kind == 'poll':
        # The pre-lock task's own entry point, as `prelock --tick --discord` runs it.
        try:
            dl = poll(WS, WS, discord=True)
        except Exception as exc:
            dl = {'status': 'exception', 'error': repr(exc)}
        al = dl.get('fantasy_alerts') or {}
    else:
        try:
            dl = deadline_tick(WS, WS)
        except Exception as exc:
            dl = {'status': 'exception', 'error': repr(exc)}
        try:
            al = alerts.run_alerts(WS, WS, discord_enabled=True, webhook_url=WEBHOOK)
        except Exception as exc:
            al = {'status': 'exception', 'error': repr(exc)}
    entry = {'at': now().isoformat(), 'kind': kind, 'deadline': dl.get('status'),
             'teams': {s: t.get('save_status') for s, t in (dl.get('teams') or {}).items()},
             'tool_team': dl.get('tool_team'), 'alerts': {k: (v.get('delivery_state') if isinstance(v, dict) else v)
                                                          for k, v in al.items() if k != 'requires_review'},
             'posts': len(POSTS) - before}
    if dl.get('status') == 'exception' or al.get('status') == 'exception':
        entry['errors'] = [dl.get('error'), al.get('error')]
    LOG.append(entry)

def weekend(rnd):
    event_sessions = WEEKENDS[(2026, rnd)]
    lock = market.instant(market.fantasy_lock_session(2026, event_sessions)['SessionStartDateISO8601'])
    start = (lock - timedelta(days=2)).replace(minute=3, second=0, microsecond=0)
    times = []
    t = start
    while t < lock:
        times.append((t, 'hourly'))
        t += timedelta(hours=1)
    if not HOURLY_ONLY:
        t = lock - timedelta(minutes=90)
        while t < lock:
            times.append((t, 'poll'))
            t += timedelta(minutes=2)
    # Background six-hourly market collection, as the hourly runner does.
    saves = (lock - timedelta(hours=30)).replace(minute=30, second=0, microsecond=0)
    times.append((saves, 'kyle_saves'))
    times.sort()
    for t, kind in times:
        CLOCK['now'] = t
        if kind == 'kyle_saves':
            market.collect(WS, force=True, official_only=True)
            for slot in ('T1', 'T2') + (('T3',) if rnd == ROUNDS[0] else ()):
                save_hand(slot, HAND[slot])
            continue
        if kind == 'hourly' and t.hour % 6 == 0:
            market.collect(WS, official_only=True)
        tick(kind)
    # After the race: collect completed points.
    CLOCK['now'] = RACE_START[rnd] + timedelta(hours=8)
    market.collect(WS, force=True)
    LOG.append({'at': now().isoformat(), 'action': f'post-race collection round {rnd}'})

for rnd in ROUNDS:
    weekend(rnd)

# ---- Results ----
out = WS / 'rehearsal'
out.mkdir()
(out / 'log.json').write_text(json.dumps(LOG, indent=2, default=str), encoding='utf-8')
(out / 'discord_posts.json').write_text(json.dumps(POSTS, indent=2, ensure_ascii=False), encoding='utf-8')
(out / 'simulated_quotes.json').write_text(json.dumps(SIMULATED, indent=2), encoding='utf-8')
rows, _, _ = market.history(WS)
summary = []
for path in sorted((WS / 'outputs/fantasy_decisions/deadlines').glob('*/T*.json')):
    rec = json.loads(path.read_text(encoding='utf-8'))
    packet = json.loads((WS / 'outputs/fantasy_decisions' / rec['file']).read_text(encoding='utf-8'))
    actual = decisions._score(packet, rows, datetime(2027, 1, 1, tzinfo=UTC))
    sel = packet['lineups'][packet['selected_action']]
    summary.append({'weekend': path.parent.name, 'slot': rec['team_slot'], 'saved_at': rec['saved_at'],
                    'primary_stage': packet['primary_stage'], 'selected_action': packet['selected_action'],
                    'plan': {k: packet['plan'][k] for k in ('current', 'held_boost', 'bank', 'free_transfers')},
                    'selected': {k: sel.get(k) for k in ('assets', 'boost', 'transfers_in', 'transfers_out', 'transfer_penalty', 'bank_left')},
                    'projected': {n: l['projected'].get(packet['primary_stage']) for n, l in packet['lineups'].items()},
                    'actual': {n: v.get('points') for n, v in actual.items()}})
(out / 'frozen_picks.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
starts = []
for path in sorted((WS / 'outputs/fantasy_decisions').glob('*.json')):
    rec = json.loads(path.read_text(encoding='utf-8'))
    if rec.get('record_type') == 'starting_team':
        starts.append({'saved_at': rec['saved_at'], 'round': rec['weekend']['round'], 'slot': rec['team_slot'],
                       'name': rec.get('team_name'), 'plan': {k: rec['plan'][k] for k in ('current', 'held_boost', 'bank', 'free_transfers')}})
(out / 'starting_teams.json').write_text(json.dumps(starts, indent=2), encoding='utf-8')
print(json.dumps({'posts': len(POSTS), 'frozen': len(summary), 'starts': len(starts), 'simulated_quotes': len(SIMULATED)}))
