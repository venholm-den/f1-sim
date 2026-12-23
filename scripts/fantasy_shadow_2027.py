"""One offline pass over saved Fantasy decisions and completed local markets."""
import argparse
from datetime import timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.fantasy_horizon_replay import forecast
from src.app_services import fantasy_decisions as decisions
from src.app_services.fantasy_strategy import _outlook
from src.fantasy_market import archive_root, history, instant, number, utc_now
from src.fantasy_rolling import plan_rolling


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def checked(path):
    packet = json.loads(path.read_text(encoding='utf8'))
    if packet.pop('checksum') != decisions._packet_digest(packet):
        raise ValueError(f'Changed shadow record {path.name}')
    return packet


def publish(path, packet):
    """Publish a complete file without replacing an existing checkpoint."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as tmp:
        file = Path(tmp)/'entry.json'
        file.write_text(json.dumps(dict(packet, checksum=decisions._packet_digest(packet)),
                                   indent=2, allow_nan=False), encoding='utf8')
        os.link(file, path)


def proposals(workspace, rows, packet, now, direct=None):
    event, plan = packet['weekend'], packet['plan']
    if (not plan['current'] or not plan['held_boost'] or packet['multiplier'] != 2
            or plan['include'] or plan['exclude'] or packet['starting_team']['status'] != 'saved'):
        raise ValueError('Need an unrestricted saved team with its double boost')
    pool = packet['projections'][packet['primary_stage']]
    weeks, remaining, _ = _outlook(workspace, rows, event, pool, now)
    prior = []
    for a in rows:
        if a['source'] != 'f1fantasytools' or a['points_status'] != 'completed':
            continue
        y, n = int(a['season']), int(a['round'])
        if (2026 <= y and (y,n) < (2027,event['round']) and instant(a['captured_at'])
                and instant(a['captured_at']) <= now and number(a['actual_points']) is not None
                and (a['asset_type'] != 'driver' or a['is_active'] == 'true')):
            prior.append(dict(season=y, round=n, asset_id=a['code'], asset_type=a['asset_type'],
                              event=a['event'], actual_points=number(a['actual_points']),
                              sprint_points=number(a['sprint_points'])))
    prior.sort(key=lambda a: (a['season'], a['round']))
    quote = [dict(season=2027, round=event['round'], asset_id=a['code'], code=a['code'],
                  asset_type=a['asset_type'], price=float(a['price'])) for a in packet['quote']]
    form, = forecast(quote, prior, [dict(name=event['event'], sprint=event['sprint'])], momentum=False)
    primary = 'Direct' if direct else 'Simulation'
    if direct:
        weeks[0] = dict(weeks[0], **direct)
        pool = weeks[0]
    blend = form.copy()
    for kind in ('drivers', 'constructors'):
        sim = {a['code']:a['points'] for a in pool[kind]}
        blend[kind] = [dict(a, points=(a['points']+sim[a['code']])/2) for a in form[kind]]
    models = {primary:weeks[0], 'Form':form, 'Equal':blend}
    picks = {decisions.KEEP:packet['lineups'][decisions.KEEP],
             'Saved':packet['lineups'][packet['selected_action']]}
    for name, opening in models.items():
        picks[name] = plan_rolling([opening, *weeks[1:3]], plan['current'], plan['bank'],
                                   plan['free_transfers'], rules=packet['team_rules'],
                                   triple_available=False, rounds_left=remaining)['steps'][0]
    gains = {}
    for name in (primary, 'Form'):
        pool = models[name]
        pts = {a['code']:a['points'] for a in pool['drivers'] + pool['constructors']}
        keep = decisions._team_score(picks[decisions.KEEP], pts, 2)[0]
        gains[name] = {k:round(decisions._team_score(picks[k], pts, 2)[0]-keep, 2)
                       for k in (decisions.KEEP, 'Equal', primary, 'Form')}
    winner = max(gains['Form'], key=lambda k:min(v[k] for v in gains.values()))
    picks['Consensus'] = picks[winner]
    return dict(lineups=picks, winner=winner, gains=gains, prior_rows=len(prior), horizon=min(3, remaining))


def freeze(path, workspace, rows, store, library=None):
    replay = decisions.replay_decision(path)
    packet = json.loads(path.read_text(encoding='utf8'))
    event, slot = packet['weekend'], packet['team_slot']
    if (packet['version'] != 4 or replay['packet_sha256'] != decisions._packet_digest(
            {k:v for k,v in packet.items() if k != 'packet_sha256'})
            or slot not in decisions.TEAM_SLOTS or packet['plan']['team_slot'] != slot
            or event['season'] != 2027 or decisions.FANTASY_SCORING['season'] != 2027
            or packet['team_rules'] != decisions.FANTASY_SCORING['team']):
        raise ValueError('Unverified team, evidence or season')
    now = utc_now()
    lock = instant(event['lock'])
    start, end = lock-timedelta(minutes=20), lock-timedelta(minutes=15)
    schedule = archive_root(workspace)/'schedules/2027.json'
    if not (start <= instant(packet['saved_at']) <= now <= end
            and now - instant(packet['quote_time']) < timedelta(minutes=5)
            and decisions._weekend(workspace, now) == event
            and packet['market_capture']['schedule_sha256'] == digest(schedule)):
        raise ValueError('Outside final capture window or stale evidence')
    target = store/f"R{event['round']:02d}-{slot}.json"
    if target.exists():
        if checked(target)['source'] != replay['packet_sha256']:
            raise ValueError('A different decision already occupies this slot')
        return 'already_captured'
    eligible = decisions._week_rows(rows, event)
    observed = {(r['asset_type'], r['asset_id']):(r['code'], number(r['price'])) for r in eligible
                if r['captured_at'] == packet['quote_time'] and r['points_status'] == 'unavailable'
                and r['is_active'].lower() in ('true','1')}
    if not observed or observed != {(a['asset_type'], a['asset_id']):(a['code'], number(a['price']))
                                    for a in packet['quote']}:
        raise ValueError('Pre-lock market differs from saved quote')
    pair = None
    if library is not None:
        from scripts.direct_shadow import build
        pair = build(path.parents[2], workspace, library, packet)
    result = proposals(workspace, rows, packet, now, pair['direct'] if pair else None)
    if pair:
        result['paired_forecast'] = pair
    finished = utc_now()
    if (not now <= finished <= end or finished-instant(packet['quote_time']) >= timedelta(minutes=5)
            or digest(schedule) != packet['market_capture']['schedule_sha256']):
        raise ValueError('Capture window expired or schedule changed')
    publish(target, dict(result, weekend=event, slot=slot, stage=packet['primary_stage'],
                         source=replay['packet_sha256'], quote=packet['quote'], multiplier=2,
                         captured=finished.isoformat(), schedule=digest(schedule)))
    return 'captured'


def settle(path, rows):
    data = checked(path)
    score = path.parent/'scores'/path.name
    if score.exists():
        record = checked(score)
        if record['capture'] != digest(path):
            raise ValueError('Mismatched capture and score')
        return record
    now = utc_now()
    event = data['weekend']
    if now < instant(event['lock']):
        return None
    completed = [r for r in decisions._week_rows(rows, event) if r['points_status']=='completed'
                 and instant(r['captured_at']) and instant(event['lock']) <= instant(r['captured_at']) <= now]
    if not completed:
        return None
    stamp = max((r['captured_at'] for r in completed), key=instant)
    latest = [r for r in completed if r['captured_at']==stamp]
    if len({(r['asset_type'],r['asset_id']) for r in latest}) != len(latest):
        raise ValueError('Duplicate result identities')
    scores = decisions._score(data, latest, now)
    if not scores:
        return None
    result = dict(capture=digest(path), results=decisions._packet_digest(latest), scored=now.isoformat(),
                  stage=data['stage'], round=event['round'], slot=data['slot'], scores=scores)
    publish(score, result)
    return result


def tick(local, workspace, store, library=None):
    if decisions.FANTASY_SCORING['season'] != 2027:
        return dict(status='rules_pending', activated=False)
    rows, _, errors = history(workspace)
    if errors:
        raise ValueError('Market archive failed integrity checks')
    root = Path(__file__).resolve().parents[1]
    files = [Path(__file__), *[root/'src'/name for name in (
        'fantasy_rolling.py', 'fantasy_team.py', 'fantasy_market.py', 'model_config.py',
        'app_services/fantasy_decisions.py', 'app_services/fantasy_strategy.py')],
        root/'scripts/fantasy_horizon_replay.py']
    if library is not None:
        from scripts.direct_shadow import SOURCES
        files.extend(root/name for name in SOURCES)
    suite = dict(cohort='direct_form' if library is not None else 'simulation_form', files={p.name:digest(p) for p in files}, rules=decisions.FANTASY_SCORING['team'])
    pin = store/'suite.json'
    if pin.exists() and checked(pin) != suite:
        raise ValueError('Use a new store for changed code or rules')
    event = decisions._weekend(workspace, utc_now())
    captures = {}
    if event and event['season']==2027 and event['open']:
        lock = instant(event['lock'])
        start, end = lock-timedelta(minutes=20), lock-timedelta(minutes=15)
        for path in sorted((local/'outputs/fantasy_decisions').glob('comparison-*.json')):
            packet = json.loads(path.read_text(encoding='utf8'))
            if packet.get('weekend') != event or packet.get('version') != 4:
                continue
            if not start <= instant(packet['saved_at']) <= utc_now() <= end:
                continue
            if not pin.exists():
                publish(pin, suite)
            captures[path.name] = freeze(path, workspace, rows, store, library)
    scored = []
    for path in sorted(store.glob('R*-T*.json')):
        if not pin.exists():
            raise ValueError('Missing source pin')
        result = settle(path, rows)
        if result:
            scored.append(result)
    summary = {}
    for record in scored:
        group = summary.setdefault(record['stage']+'_'+record['slot'], [])
        group.append(record['scores']['Consensus']['gain'])
    by_stage = {k:dict(locks=len(v), mean_vs_keep=round(sum(v)/len(v), 2)) for k,v in summary.items()}
    return dict(status='review', activated=False, captures=captures, scored=scored, summary=by_stage)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('local','workspace','store'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--direct', type=Path, metavar='LIBRARY_WORKSPACE',
                        help='Use a distinct Direct/form cohort with the supplied historical library workspace')
    args = parser.parse_args()
    print(json.dumps(tick(args.local, args.workspace, args.store, args.direct), indent=2))
