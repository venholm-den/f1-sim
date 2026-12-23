"""Public Fantasy feeds: immutable captures and a separate, source-labelled archive.

No account, private export API, or scoring-rule inference is used. Historical
round prices retain the source's meaning; they are never treated as an observed
pre-race quote. Official live prices can be snapshotted for future races only.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import uuid

import requests

OFFICIAL = 'https://fantasy.formula1.com'
TOOLS = 'https://f1fantasytools.com'
FIRST_SEASON = 2023
MARKET_REFRESH_INTERVAL = timedelta(hours=6)
FIELDS = ['source', 'season', 'round', 'event', 'country', 'race_start',
          'asset_type', 'asset_id', 'code', 'name', 'team', 'is_active',
          'price', 'price_change', 'price_basis', 'actual_points', 'points_status',
          'qualifying_points', 'sprint_points', 'race_points', 'season_points',
          'captured_at', 'source_url']


def utc_now():
    return datetime.now(timezone.utc)


def number(value):
    try:
        parsed = float(value)
        return parsed if math.isfinite(parsed) else None
    except (TypeError, ValueError):
        return None


def instant(value):
    try:
        parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed
    except (TypeError, ValueError):
        return None


def archive_root(workspace):
    return Path(workspace) / 'data' / 'fantasy_market'


def _read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {} if default is None else default


def _atomic_json(path, value):
    temporary = path.with_suffix('.' + uuid.uuid4().hex + '.tmp')
    temporary.write_bytes(json.dumps(value, indent=2, ensure_ascii=False).encode('utf-8'))
    os.replace(temporary, path)


@contextmanager
def _collection_lock(root):
    root.mkdir(parents=True, exist_ok=True)
    with (root / '.collector.lock').open('a+b') as stream:
        if stream.tell() == 0:
            stream.write(b'0')
            stream.flush()
        stream.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError('Fantasy collection is already running.') from exc
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == 'nt':
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


def parse_tools(payload, year, captured_at, url):
    season = payload['seasonResult']
    if int(season['season']) != year or not isinstance(season['raceResults'], dict):
        raise ValueError('Historical Fantasy feed season/schema mismatch.')
    races = {int(r['roundNumber']): r for r in payload['races']}
    rows = []
    for raw_round, result in season['raceResults'].items():
        round_number = int(raw_round)
        race = races.get(round_number)
        if race is None:
            raise ValueError('Fantasy round is missing its source event metadata.')
        for kind, key in [('driver', 'drivers'), ('constructor', 'constructors')]:
            assets = result[key]
            constructors = {x['id']: x['abbreviation'] for x in result['constructors']}
            for asset in assets:
                sessions = asset.get('raceResult') or {}
                def points(code):
                    return number(sessions.get(code, {}).get('totalPoints', {}).get('points'))
                actual = number(asset.get('totalPoints'))
                start = instant(race.get('start_times', {}).get('race'))
                captured = instant(captured_at)
                completed = (points('R') is not None and start is not None
                             and captured is not None and start <= captured)
                active = asset.get('isActive')
                rows.append(dict(zip(FIELDS, [
                    'f1fantasytools', year, round_number, race['name'], race.get('countryName', ''),
                    race.get('start_times', {}).get('race', ''), kind, str(asset['id']),
                    asset['abbreviation'], asset.get('name', asset['abbreviation']),
                    constructors.get(asset.get('constructorId'), ''),
                    '' if active is None else str(active).lower(), number(asset.get('price')),
                    number(asset.get('priceChange')), 'source_reported_round',
                    actual if completed else None, 'completed' if completed else 'unavailable',
                    points('Q'), points('S'), points('R'), None, captured_at, url,
                ])))
    if not rows:
        raise ValueError('Historical Fantasy feed contained no assets.')
    identities = {(r['round'], r['asset_type'], r['asset_id']) for r in rows}
    if len(identities) != len(rows):
        raise ValueError('Historical Fantasy feed contains duplicate assets.')
    return rows


def official_weekends(payload):
    groups = {}
    for item in payload['Data']['Value']:
        key = (int(item['Season']), int(item['GamedayId']))
        groups.setdefault(key, []).append(item)
    return groups


def fantasy_lock_session(year, sessions):
    """Identify the archived game lock session, including the 2026 Sprint feed alias."""
    by_type = {row['SessionType']: row for row in sessions}
    sprint = {'Sprint', 'Sprint Qualifying', 'Sprint Shootout'} & by_type.keys()
    if not sprint:
        return by_type.get('Qualifying')
    if year == 2026:
        # The 2026 Fantasy feed labelled the Sprint start "Sprint Qualifying".
        # Prefer an explicit Sprint row when the feed lists both sessions.
        return next((by_type[kind] for kind in ('Sprint', 'Sprint Qualifying', 'Sprint Shootout')
                     if kind in by_type), None)
    return None


def sprint_fantasy_lock(workspace, context):
    """Read the game lock for this exact Sprint weekend from its Fantasy archive."""
    year, rnd = int(context['year']), int(context['round'])
    schedule = _read_json(archive_root(workspace) / 'schedules' / f'{year}.json', {})
    try:
        rows = [row for row in official_weekends(schedule).get((year, rnd), [])
                if row['MeetingName'].casefold() == context['event'].casefold()]
        if not any(row['SessionType'] in {'Sprint', 'Sprint Qualifying', 'Sprint Shootout'} for row in rows):
            return None
        session = fantasy_lock_session(year, rows)
        race = next((row for row in rows if row['SessionType'] == 'Race'), None)
        lock = instant(session['SessionStartDateISO8601']) if session else None
        start = instant(race['SessionStartDateISO8601']) if race else None
        return lock if lock and start and lock < start else None
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def parse_official(payload, weekend, captured_at, url):
    race = next((r for r in weekend if r['SessionType'] == 'Race'), None)
    if race is None:
        raise ValueError('Official Fantasy weekend has no race metadata.')
    completed = int(race['GDStatus']) == 4
    started = any(int(r.get('GDStatus', 0)) >= 3 for r in weekend)
    status = 'completed' if completed else 'provisional' if started else 'unavailable'
    rows = []
    for asset in payload['Data']['Value']:
        kind = str(asset['PositionName']).lower()
        if kind not in {'driver', 'constructor'}:
            continue
        rows.append(dict(zip(FIELDS, [
            'official', int(race['Season']), int(race['GamedayId']), race['MeetingName'],
            race.get('CountryName', ''), race['SessionStartDateISO8601'], kind,
            str(asset['PlayerId']), asset['DriverTLA'], asset.get('FUllName', ''),
            asset.get('TeamName', ''), str(asset.get('IsActive', '')) == '1',
            number(asset.get('Value')), None, 'official_feed_quote',
            number(asset.get('GamedayPoints')) if started else None, status,
            number(asset.get('QualifyingPoints')) if started else None,
            number(asset.get('SprintPoints')) if started else None,
            number(asset.get('RacePoints')) if completed else None,
            number(asset.get('OverallPpints')), captured_at, url,
        ])))
    if not rows or not any(r['asset_type'] == 'constructor' for r in rows):
        raise ValueError('Official Fantasy feed contained no driver/constructor market.')
    if len({r['asset_id'] for r in rows}) != len(rows):
        raise ValueError('Official Fantasy feed contains duplicate asset identifiers.')
    return rows


def collect(workspace, years=None, *, force=False, now=None, fetch=None, official_only=False, clock=None):
    """Fetch current feeds every six hours; completed older seasons only once.

    A capture is published atomically after parsing succeeds. Failed sources keep
    their last successful capture and retry after one hour. Other sources continue.
    """
    # Explicit now gives historical fixtures a fixed clock. Live requests timestamp
    # each response separately so a slow HTTP call cannot cross a lock unnoticed.
    clock = clock or (utc_now if now is None else lambda: now)
    now = now or clock()
    requested = sorted(set(int(y) for y in (years or [now.year])))
    if any(y < FIRST_SEASON or y > now.year for y in requested):
        raise ValueError(f'Fantasy history is available from {FIRST_SEASON} through {now.year}.')
    root = archive_root(workspace)
    session = requests.Session()
    session.headers['User-Agent'] = 'F1Sim-FantasyArchive/1.0 (personal local statistics archive)'
    def request(url):
        response = session.get(url, timeout=(10, 35))
        response.raise_for_status()
        return response.json()
    fetch = fetch or request
    with _collection_lock(root):
        index = _read_json(root / 'index.json', {'captures': {}, 'attempts': {}})
        captures = index.setdefault('captures', {})
        attempts = index.setdefault('attempts', {})
        results = []
        stamp = now.isoformat()
        def due(key, historical=False):
            previous = captures.get(key)
            attempted = instant(attempts.get(key, {}).get('at'))
            retry_hours = 6 if attempts.get(key, {}).get('status') == 'ok' else 1
            if not force and attempted and now - attempted < timedelta(hours=retry_hours):
                return False
            captured = instant((previous or {}).get('captured_at'))
            return force or not captured or (not historical and now - captured >= MARKET_REFRESH_INTERVAL)
        def capture(key, url, parser, schedule_hash=None):
            try:
                requested_at = clock()
                payload = fetch(url)
                received_at = clock()
                rows = parser(payload, received_at.isoformat(), url)
                available = clock()
                if not requested_at <= received_at <= available:
                    raise ValueError('Clock moved backwards during collection.')
                for row in rows:
                    row['captured_at'] = available.isoformat()
                folder = root / 'captures' / (available.strftime('%Y%m%dT%H%M%S%fZ') + '_' + key + '_' + uuid.uuid4().hex[:6])
                folder.mkdir(parents=True)
                raw = json.dumps(payload, ensure_ascii=False).encode('utf-8')
                (folder / 'raw.json').write_bytes(raw)
                with (folder / 'rows.csv').open('w', newline='', encoding='utf-8') as stream:
                    writer = csv.DictWriter(stream, fieldnames=FIELDS)
                    writer.writeheader()
                    writer.writerows(rows)
                manifest = {'key': key, 'source_url': url, 'captured_at': available.isoformat(),
                            'requested_at': requested_at.isoformat(), 'received_at': received_at.isoformat(),
                            'row_count': len(rows), 'raw_sha256': hashlib.sha256(raw).hexdigest(),
                            'rows_sha256': hashlib.sha256((folder / 'rows.csv').read_bytes()).hexdigest(),
                            'folder': str(folder.relative_to(root))}
                if schedule_hash:
                    manifest['schedule_sha256'] = schedule_hash
                _atomic_json(folder / 'manifest.json', manifest)
                captures[key] = manifest
                attempts[key] = {'at': stamp, 'status': 'ok'}
                results.append({'key': key, 'status': 'updated', 'rows': len(rows)})
            except Exception as exc:
                # URLs and credentials from exception text are never copied to the UI/log.
                attempts[key] = {'at': stamp, 'status': 'error', 'error': type(exc).__name__}
                results.append({'key': key, 'status': 'error', 'error': type(exc).__name__})
        for year in requested:
            key = f'tools_{year}'
            if not official_only and due(key, historical=year < now.year):
                capture(key, f'{TOOLS}/api/statistics/{year}',
                        lambda p, at, url, y=year: parse_tools(p, y, at, url))
        if now.year in requested and due(f'official_{now.year}'):
            try:
                url = f'{OFFICIAL}/feeds/schedule/raceday_en.json'
                requested_at = clock()
                schedule = fetch(url)
                received_at = clock()
                groups = official_weekends(schedule)
                # The current gameweek contains current purchasable quotes. Also
                # collect the last completed week, even if the next has opened.
                current = [k for k, w in groups.items() if k[0] == now.year
                           and any(int(r.get('GDIsCurrent', 0)) == 1 for r in w)]
                completed = [k for k, w in groups.items() if k[0] == now.year
                             and any(r['SessionType'] == 'Race' and int(r['GDStatus']) == 4 for r in w)]
                # Deadline polls must not needlessly refetch past gameweeks.
                targets = set(current if official_only else current + sorted(completed)[-1:])
                if not targets:
                    raise ValueError('Official feed has no current or completed weekend.')
                folder = root / 'schedules'
                revisions = folder / 'revisions' / str(now.year)
                revisions.mkdir(parents=True, exist_ok=True)
                schedule_bytes = json.dumps(schedule, indent=2, ensure_ascii=False).encode('utf-8')
                schedule_hash = hashlib.sha256(schedule_bytes).hexdigest()
                version = revisions / f'{schedule_hash}.json'
                if not version.exists():
                    with version.open('xb') as stream:
                        stream.write(schedule_bytes)
                elif version.read_bytes() != schedule_bytes:
                    raise ValueError('Archived Fantasy schedule checksum failed.')
                schedule_at = clock()
                if not requested_at <= received_at <= schedule_at:
                    raise ValueError('Clock moved backwards during schedule collection.')
                _atomic_json(revisions / f'observed-{uuid.uuid4().hex}.json',
                             {'schedule_sha256': schedule_hash, 'requested_at': requested_at.isoformat(),
                              'received_at': received_at.isoformat(), 'captured_at': schedule_at.isoformat(),
                              'source_url': url})
                _atomic_json(folder / f'{now.year}.json', schedule)
                for year, round_number in sorted(targets):
                    key = f'official_{year}_{round_number}'
                    if due(key):
                        capture(key, f'{OFFICIAL}/feeds/drivers/{round_number}_en.json',
                                lambda p, at, u, w=groups[(year, round_number)]: parse_official(p, w, at, u), schedule_hash)
                failed = any(r['key'].startswith('official_') and r['status'] == 'error' for r in results)
                attempts[f'official_{now.year}'] = {'at': stamp, 'status': 'error' if failed else 'ok'}
            except Exception as exc:
                attempts[f'official_{now.year}'] = {'at': stamp, 'status': 'error', 'error': type(exc).__name__}
                results.append({'key': f'official_{now.year}', 'status': 'error', 'error': type(exc).__name__})
        _atomic_json(root / 'index.json', index)
        rebuild_csv(root, index)
    return {'status': 'updated' if results else 'not_due', 'results': results,
            'archive': str(root)}


def _capture_folder(root, manifest):
    # Captures written on Windows record the folder with backslashes.
    folder = (root / str(manifest['folder']).replace('\\', '/')).resolve()
    if not folder.is_relative_to(root.resolve()):
        raise ValueError('Fantasy capture path is outside its archive.')
    return folder


def _capture_rows(root, manifest):
    folder = _capture_folder(root, manifest)
    if manifest.get('schedule_sha256'):
        year = int(manifest['key'].split('_')[1])
        digest = manifest['schedule_sha256']
        version = root / 'schedules' / 'revisions' / str(year) / f'{digest}.json'
        if len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest) or hashlib.sha256(version.read_bytes()).hexdigest() != digest:
            raise ValueError('Archived Fantasy schedule checksum failed.')
    path = folder / 'rows.csv'
    if hashlib.sha256(path.read_bytes()).hexdigest() != manifest['rows_sha256']:
        raise ValueError('Fantasy capture checksum failed.')
    with path.open(encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream))


def rebuild_csv(root, index):
    """Latest version of each source/week; older immutable versions remain saved."""
    temporary = root / ('weekly_history.' + uuid.uuid4().hex + '.tmp')
    with temporary.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        for key, capture in sorted(index['captures'].items()):
            writer.writerows(_capture_rows(root, capture))
    os.replace(temporary, root / 'weekly_history.csv')


def history(workspace):
    root = archive_root(workspace)
    index = _read_json(root / 'index.json', {'captures': {}, 'attempts': {}})
    rows, errors = [], []
    for key, capture in index.get('captures', {}).items():
        try:
            rows.extend(_capture_rows(root, capture))
        except (OSError, ValueError, KeyError):
            errors.append(f'{key}: capture unavailable or checksum failed')
    return rows, index, errors


def snapshot_prices(workspace, metadata, output_dir, *, now=None):
    """Use observed official prices only for the exact upcoming source event.

    Historical source prices are deliberately excluded. The quote must have been
    captured this week, before race start, and before this simulation began.
    """
    now = now or utc_now()
    rows, _, _ = history(workspace)
    eligible = []
    for row in rows:
        captured, race = instant(row['captured_at']), instant(row['race_start'])
        if (row['source'] == 'official' and row['asset_type'] == 'driver'
                and row['is_active'].lower() in {'true', '1'}
                and int(row['season']) == int(metadata['year'])
                and row['event'].casefold() == str(metadata['event']).casefold()
                and captured and race and race > now >= captured
                and now - captured < timedelta(days=7) and number(row['price']) is not None):
            eligible.append(row)
    if not eligible:
        return None
    latest = max(row['captured_at'] for row in eligible)
    eligible = [r for r in eligible if r['captured_at'] == latest]
    if len({r['code'] for r in eligible}) != len(eligible):
        return None
    path = Path(output_dir) / 'fantasy_market_prices.csv'
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=['Driver', 'Team', 'fantasy_price', 'captured_at', 'source_url'])
        writer.writeheader()
        writer.writerows({'Driver': r['code'], 'Team': r['team'], 'fantasy_price': r['price'],
                          'captured_at': r['captured_at'], 'source_url': r['source_url']} for r in eligible)
    return str(path)


def _flag(session, key):
    return bool(number(((session or {}).get(key) or {}).get('points')))


def _position(value):
    parsed = number(value)
    return int(parsed) if parsed is not None else None


def scored_archive_records(payload, season, *, before_round=None):
    """Driver and constructor inputs from a tools capture, with actual points.

    The inputs are what happened (places, passes, flags); the actual session
    totals stay alongside so a scoring table can be checked against them.
    Drivers who did not take part in a round (no race status) are left out.
    """
    drivers, constructors = [], []
    for raw_round, result in payload['seasonResult']['raceResults'].items():
        round_number = int(raw_round)
        if before_round is not None and round_number >= before_round:
            continue
        for asset in result['drivers']:
            if asset.get('raceDnf') is None:
                continue
            sessions = asset.get('raceResult') or {}
            q, r, s = sessions.get('Q') or {}, sessions.get('R') or {}, sessions.get('S')
            row = {
                'season': int(season), 'round': round_number, 'sim_id': round_number,
                'Driver': asset['abbreviation'], 'Team': asset.get('constructorId', ''),
                'qualifying_position': _position(asset.get('qualifyingPosition')),
                'qualifying_not_classified': _flag(q, 'notClassifiedPoints'),
                'qualifying_disqualified': _flag(q, 'disqualifiedPoints'),
                'finish_position': _position(asset.get('racePosition')),
                'positions_gained': number(asset.get('racePositionsGained')) or 0.0,
                'overtakes': number(asset.get('raceOvertakes')) or 0.0,
                'fastest_lap': bool(asset.get('raceFastestLap')),
                'dotd': bool(asset.get('raceDriverOfTheDay')),
                'classified': not _flag(r, 'notClassifiedPoints'),
                'disqualified': _flag(r, 'disqualifiedPoints'),
                'actual_qualifying': number((q.get('totalPoints') or {}).get('points')) or 0.0,
                'actual_race': number((r.get('totalPoints') or {}).get('points')) or 0.0,
                'actual_sprint': None, 'actual_total': number(asset.get('totalPoints')),
            }
            if s:
                row.update({
                    'sprint_position': _position(asset.get('sprintPosition')),
                    'sprint_positions_gained': number(asset.get('sprintPositionsGained')) or 0.0,
                    'sprint_overtakes': number(asset.get('sprintOvertakes')) or 0.0,
                    'sprint_fastest_lap': bool(asset.get('sprintFastestLap')),
                    'sprint_classified': not _flag(s, 'notClassifiedPoints'),
                    'sprint_disqualified': _flag(s, 'disqualifiedPoints'),
                    'actual_sprint': number((s.get('totalPoints') or {}).get('points')) or 0.0,
                })
            drivers.append(row)
        for asset in result['constructors']:
            race = (asset.get('raceResult') or {}).get('R') or {}
            text = str((race.get('fastestPitStopPoints') or {}).get('text') or '')
            seconds = number(text.rsplit(' ', 1)[-1].rstrip('s')) if text.endswith('s') else None
            constructors.append({
                'season': int(season), 'round': round_number, 'Team': asset['abbreviation'],
                'fastest_pit_stop_seconds': seconds,
                'overall_fastest_pit_stop': bool(asset.get('raceOverallFastestPitStop')),
                'world_record_pit_stop': _flag(race, 'worldRecordPitStopPoints'),
                'disqualified': any(_flag(sessions, 'disqualifiedPoints')
                                    for sessions in (asset.get('raceResult') or {}).values()),
                'actual_pit_stop': sum(number((race.get(key) or {}).get('points')) or 0.0 for key in (
                    'fastestPitStopPoints', 'overallFastestPitStopPoints', 'worldRecordPitStopPoints')),
                'actual_total': number(asset.get('totalPoints')),
            })
    return drivers, constructors


def latest_tools_payload(workspace, season, *, as_of=None):
    """Read a verified tools capture; bounded reads never use a later vintage."""
    root = archive_root(workspace)
    key = f'tools_{int(season)}'
    if as_of is None:
        index = _read_json(root / 'index.json', {'captures': {}})
        manifest = index.get('captures', {}).get(key)
    else:
        cutoff = instant(as_of)
        if cutoff is None:
            raise ValueError('Invalid Fantasy archive cutoff.')
        manifest = None
        for path in sorted((root / 'captures').glob(f'*_{key}_*/manifest.json'), reverse=True):
            record = _read_json(path)
            caught = instant(record.get('captured_at'))
            if record.get('key') == key and caught is not None and caught <= cutoff:
                if manifest is None or caught > instant(manifest['captured_at']):
                    manifest = record
    if not manifest:
        return None
    folder = _capture_folder(root, manifest)
    raw = (folder / 'raw.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest['raw_sha256']:
        raise ValueError('Fantasy capture checksum failed.')
    return json.loads(raw)


def expected_pit_stop_points(payload, season, team_by_driver, rounds=8, *, before_round=None):
    """Each team's mean pit-stop points over its last few archived races.

    The archive names constructors by its own codes, so each one is matched to
    the run's team through the drivers it fielded. team_by_driver maps driver
    code to the run's team name.
    """
    limit = int(before_round) if before_round is not None else None
    drivers, constructors = scored_archive_records(payload, season, before_round=limit)
    votes = {}
    for row in drivers:
        team = team_by_driver.get(row['Driver'])
        if team:
            votes.setdefault(row['Team'], {}).setdefault(team, 0)
            votes[row['Team']][team] += 1
    names = {code: max(counts, key=counts.get) for code, counts in votes.items()}
    history = {}
    for row in sorted(constructors, key=lambda r: r['round']):
        if row['Team'] in names and row['actual_total'] is not None:
            history.setdefault(names[row['Team']], []).append(row['actual_pit_stop'])
    return {team: sum(values[-rounds:]) / len(values[-rounds:]) for team, values in history.items() if values}
