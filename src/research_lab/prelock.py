"""Read-only coverage audit for forecasts frozen before the official Fantasy lock."""

from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

from src.app_services.automation_feed import cached_snapshot
from src.fantasy_market import OFFICIAL, archive_root, fantasy_lock_session, official_weekends


STAGES = ('PRE', 'FP1', 'FP2', 'FP3', 'SQ')
SPRINT_SESSIONS = {'Sprint', 'Sprint Qualifying', 'Sprint Shootout'}


def _utc(value):
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError('Timestamp has no UTC offset.')
    return stamp.astimezone(timezone.utc)


def _read_calendar(workspace):
    weekends, issues = {}, []
    for path in sorted((archive_root(workspace) / 'schedules').glob('*.json')):
        try:
            raw = path.read_bytes()
            groups = official_weekends(json.loads(raw))
            year = int(path.stem)
        except (OSError, KeyError, TypeError, ValueError):
            issues.append(f'{path.name}: unreadable official Fantasy calendar.')
            continue
        checksum = sha256(raw).hexdigest()
        for (season, number), sessions in groups.items():
            if season != year:
                continue
            races = [row for row in sessions if row.get('SessionType') == 'Race']
            if len(races) != 1 or not races[0].get('MeetingName'):
                issues.append(f'{season} round {number}: official Fantasy race identity unavailable.')
                continue
            race, = races
            event = race['MeetingName']
            sprint = any(row.get('SessionType') in SPRINT_SESSIONS for row in sessions)
            result = {'season': season, 'round': number, 'event': event, 'sprint': sprint,
                      'lock_utc': None, 'lock_session': None, 'race_start_utc': None, 'stages': {},
                      'exclusions': Counter(), 'calendar_sha256': checksum}
            weekends[(season, number)] = result
            try:
                if (any(row['MeetingName'] != event for row in sessions)
                        or len({row['SessionType'] for row in sessions}) != len(sessions)):
                    raise ValueError('Conflicting official Fantasy schedule rows.')
                lock_session = fantasy_lock_session(season, sessions)
                race_start = _utc(race['SessionStartDateISO8601'])
                result['race_start_utc'] = race_start.isoformat()
                if lock_session is None:
                    continue
                lock = _utc(lock_session['SessionStartDateISO8601'])
                if lock < race_start:
                    result.update(lock_utc=lock.isoformat(), lock_session=lock_session['SessionType'])
            except (KeyError, TypeError, ValueError):
                issues.append(f'{season} round {number}: official Fantasy lock could not be established.')
    return weekends, issues


def _check(manifest, weekend, now):
    context = manifest['context']
    if manifest.get('category') != 'prospective':
        return 'outside_prospective'
    stage = context.get('session')
    if stage not in (('PRE', 'FP1', 'SQ') if weekend['sprint'] else STAGES[:-1]):
        return 'outside_prelock_stages'
    if not weekend['lock_utc']:
        return 'lock_unavailable'
    lock = _utc(weekend['lock_utc'])
    cutoff = _utc(context['data_cutoff_utc'])
    created = _utc(manifest['created_at_utc'])
    if (context['event'].casefold() != weekend['event'].casefold()
            or _utc(context['race_start_utc']) != _utc(weekend['race_start_utc'])):
        return 'calendar_mismatch'
    if not cutoff <= created <= now:
        return 'invalid_timeline'
    if created >= lock:
        return 'finished_at_or_after_lock'
    if stage != 'PRE' and context.get('session_evidence', {}).get(stage) != 'completed_session_data':
        return 'unconfirmed_session'
    return None


def audit_prelock(workspace, calendar_workspace=None, *, now=None):
    """List the latest eligible run per stage and count exclusions across local archives."""
    now = now or datetime.now(timezone.utc)
    calendar_workspace = Path(calendar_workspace if calendar_workspace is not None else workspace).resolve()
    roots = dict.fromkeys((Path(workspace).resolve(), calendar_workspace))
    weekends, issues = _read_calendar(calendar_workspace)
    unmatched = Counter()
    for root in roots:
        archive = (root / 'outputs/app_runs').resolve()
        for path in archive.glob('*/frozen/manifest.json'):
            folder = path.parent.parent
            if not path.resolve().is_relative_to(archive):
                continue
            weekend = None
            try:
                raw = path.read_bytes()
                manifest = json.loads(raw)
                context = manifest['context']
                weekend = weekends.get((context['year'], context['round']))
                if weekend is None:
                    unmatched['calendar_round_missing'] += 1
                    continue
                reason = _check(manifest, weekend, now)
                if reason:
                    weekend['exclusions'][reason] += 1
                    continue
                if cached_snapshot(folder) != manifest or path.read_bytes() != raw:
                    raise ValueError('Manifest changed during verification.')
                stage = context['session']
                created = _utc(manifest['created_at_utc'])
                latest = weekend['stages'].get(stage)
                stamp = created.isoformat(timespec='microseconds')
                if latest is None or (stamp, folder.name) > (latest['created_at_utc'], latest['job_id']):
                    weekend['stages'][stage] = {
                        'job_id': folder.name,
                        'created_at_utc': stamp,
                        'cutoff_utc': _utc(context['data_cutoff_utc']).isoformat(),
                        'seconds_before_lock': (_utc(weekend['lock_utc']) - created).total_seconds(),
                        'manifest_sha256': sha256(raw).hexdigest(),
                    }
            except (AttributeError, KeyError, OSError, TypeError, ValueError):
                failures = unmatched if weekend is None else weekend['exclusions']
                failures['invalid_snapshot'] += 1
    for weekend in weekends.values():
        stages = weekend['stages']
        weekend['stages'] = {stage: stages[stage] for stage in STAGES if stage in stages}
    return {
        'checked_at_utc': now.isoformat(),
        'calendar_source': f'{OFFICIAL}/feeds/schedule/raceday_en.json',
        'weekends': sorted(weekends.values(), key=lambda row: (row['season'], row['round']), reverse=True),
        'calendar_issues': issues,
        'unmatched': dict(unmatched),
    }
