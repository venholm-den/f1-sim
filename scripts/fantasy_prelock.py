"""Check or capture a pre-lock comparison for each saved Fantasy starting team."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.app_services.fantasy_decisions import capture_saved_teams, replay_decision


def deadline_tick(local, market_workspace):
    '''One scheduler invocation. No game account writes or Discord delivery.

    First the tool team (T3) starts from its last frozen pick, so the normal
    checks below compare and freeze it like any saved team.'''
    from src.app_services.fantasy_decisions import roll_tool_team
    try:
        tool = roll_tool_team(local, market_workspace)
    except (OSError, KeyError, ValueError, RuntimeError) as exc:
        tool = {'status': 'error', 'error_type': type(exc).__name__}
    result = _deadline_tick(local, market_workspace)
    if tool['status'] in {'rolled', 'needs_review', 'error'}:
        result = {**result, 'tool_team': tool}
    return result


def _deadline_tick(local, market_workspace):
    from datetime import timedelta
    from hashlib import sha256
    from uuid import uuid4

    from src.app_services.fantasy_decisions import _starting_snapshots, _weekend, comparison
    from src.fantasy_market import (_atomic_json, _collection_lock, _read_json, archive_root,
                                    collect, instant, utc_now)
    from src.model_config import FANTASY_SCORING

    started = utc_now()
    event = _weekend(market_workspace, started)
    if not event or not event['open']:
        return {'status': 'no_open_weekend'}
    lock = instant(event['lock'])
    cutoff = lock - timedelta(minutes=15)
    if started < lock - timedelta(minutes=90):
        return {'status': 'not_due'}
    if event['season'] != FANTASY_SCORING['season']:
        return {'status': 'rules_pending', 'requires_review': True}

    # A desktop and a PC workspace may share a junction to the same team
    # archive. They must share its lock and receipts as well.
    archive = Path(local) / 'outputs/fantasy_decisions/deadlines'
    folder = archive / f"{event['season']}_{event['round']:02}_{lock:%Y%m%dT%H%M%S%z}"
    check = {'checked_at': started.isoformat(), 'weekend': event, 'cutoff': cutoff.isoformat(), 'teams': {}}

    def finish(status):
        check['status'] = status
        check['requires_review'] = status in {'partial', 'deadline_changed', 'refresh_failed', 'missed_cutoff'}
        _atomic_json(folder / f'{started:%Y%m%dT%H%M%S%f}-{uuid4().hex}.json', check)
        return check

    with _collection_lock(folder):
        # Reuse the completed slot receipt even if a retry sees a new quote.
        plans = _starting_snapshots(local, event, started)
        if not plans:
            if not (folder / 'no_teams.json').exists():
                _atomic_json(folder / 'no_teams.json', {**check, 'status': 'no_saved_teams'})
            return {'status': 'no_saved_teams'}
        remaining = lock - started
        if remaining > timedelta(minutes=45):
            check['teams'] = capture_saved_teams(local, market_workspace, now=started)['teams']
            return finish('readiness')
        pending = {}
        for slot, snapshot in plans.items():
            receipt = folder / f'{slot}.json'
            if receipt.exists():
                record = json.loads(receipt.read_text(encoding='utf-8'))
                if Path(record['file']).name != record['file'] or record.get('team_slot') != slot:
                    raise ValueError('Invalid saved Fantasy packet name.')
                decision = Path(local) / 'outputs/fantasy_decisions' / record['file']
                replay = replay_decision(decision)
                if (replay['packet_sha256'] != record['packet_sha256'] or replay['weekend'] != event
                        or instant(replay['saved_at']) > cutoff):
                    raise ValueError('Saved Fantasy receipt does not match the decision.')
                check['teams'][slot] = {**record, 'save_status': 'already_saved'}
            else:
                pending[slot] = snapshot
        if not pending:
            return {'status': 'already_saved', 'teams': check['teams']}
        if started > cutoff:
            for slot in pending:
                check['teams'][slot] = {'save_status': 'missed_cutoff'}
            check.update(status='missed_cutoff', requires_review=True)
            if not (folder / 'missed.json').exists():
                _atomic_json(folder / 'missed.json', check)
            return check

        root = archive_root(market_workspace)
        key = f"official_{event['season']}_{event['round']}"

        def current_quote():
            return _read_json(root / 'index.json').get('captures', {}).get(key, {})

        quote = current_quote()
        # Force a fresh request at T-45, then use five-minute intervals so
        # transient provider and substitution conflicts can recover before T-15.
        captured = instant(quote.get('captured_at'))
        conflict = _read_json(folder / 'roster_conflict.json')
        retry_roster = captured and conflict.get('quote_time') == quote.get('captured_at')
        if (retry_roster or not captured or captured > started or started - captured >= timedelta(minutes=5)
                or captured < lock - timedelta(minutes=45) or not quote.get('schedule_sha256')):
            try:
                refresh = collect(market_workspace, force=True, official_only=True)
                if not any(r['key'] == key and r['status'] == 'updated' for r in refresh['results']):
                    return finish('refresh_failed')
                quote = current_quote()
            except (OSError, KeyError, ValueError, RuntimeError) as exc:
                check['error_type'] = type(exc).__name__
                return finish('refresh_failed')

        now = utc_now()
        if _weekend(market_workspace, now) != event:
            return finish('deadline_changed')
        if now > cutoff:
            return finish('missed_cutoff')
        check['schedule_sha256'] = quote.get('schedule_sha256')
        check['quote_time'] = quote.get('captured_at')
        schedule = root / 'schedules' / f"{event['season']}.json"
        if sha256(schedule.read_bytes()).hexdigest() != check['schedule_sha256']:
            return finish('deadline_changed')
        # Only the final five-minute window is a scoring checkpoint. Earlier
        # polls refresh the inputs and display readiness without freezing a pick.
        final = now >= cutoff - timedelta(minutes=5)
        for slot, snapshot in pending.items():
            plan = {**snapshot['plan'], 'team_slot': slot}
            try:
                data = comparison(local, market_workspace, plan, now=now)
                readiness = data['readiness']
                result = {'readiness': readiness, 'primary_stage': data.get('primary_stage'),
                          'reason': data.get('message'), 'notes': data.get('notes'), 'save_status': 'waiting'}
                check['teams'][slot] = result
                if any('roster differs' in reason for reason in (data.get('notes') or {}).values()):
                    _atomic_json(folder / 'roster_conflict.json', {'quote_time': check['quote_time']})
                if not final or not readiness['can_save'] or readiness['prices'] != 'fresh':
                    continue
                if (data['weekend'] != event or data.get('quote_time') != check['quote_time']
                        or not check['schedule_sha256'] or readiness['team'] != 'saved'
                        or _starting_snapshots(local, event, utc_now()).get(slot) != snapshot):
                    result['save_status'] = 'changed'
                    continue
                if utc_now() > cutoff:
                    result['save_status'] = 'missed_cutoff'
                    continue
                token = data['save_token']
                saved = comparison(local, market_workspace, plan, token, require_fresh=True, save_by=cutoff)
                result['save_status'] = saved['save_status']
                if result['save_status'] not in ('saved', 'already_saved'):
                    continue
                path = Path(local) / 'outputs/fantasy_decisions' / f'comparison-{token}.json'
                replay = replay_decision(path)
                if instant(replay['saved_at']) > cutoff:
                    result['save_status'] = 'missed_cutoff'
                    continue
                result.update(file=path.name, team_slot=slot, packet_sha256=replay['packet_sha256'],
                              selected_action=replay['selected_action'],
                              saved_at=replay['saved_at'], schedule_sha256=check['schedule_sha256'])
                _atomic_json(folder / f'{slot}.json', result)
            except (OSError, KeyError, ValueError, RuntimeError) as exc:
                check['teams'][slot] = {'save_status': 'failed', 'error_type': type(exc).__name__}
        if not final:
            return finish('readiness')
        if all(item['save_status'] in ('saved', 'already_saved') for item in check['teams'].values()):
            return finish('saved')
        return finish('partial')


# The pre-lock poller sends the alerts only from here on. The hourly runner
# covers the earlier moves post; this makes the T-60 reminder land on time.
QUIET = {'no_open_weekend', 'not_due', 'rules_pending', 'no_saved_teams'}


def poll(local, market_workspace, *, discord=False, env_file=None):
    """One pre-lock poller run: the deadline check, then the alerts when due.

    The hourly runner may hold a Fantasy lock at the same moment. That run is
    left alone and the next poll, a minute or two later, does the work."""
    try:
        result = deadline_tick(local, market_workspace)
    except RuntimeError as exc:
        if 'already running' not in str(exc):
            raise
        return {'status': 'busy'}
    if not discord or result.get('status') in QUIET:
        return result
    if env_file is not None:
        from dotenv import load_dotenv
        if not Path(env_file).is_file():
            raise ValueError('The selected environment file does not exist.')
        load_dotenv(env_file)
    from src.app_services.fantasy_alerts import run_alerts
    try:
        alerts = run_alerts(local, market_workspace, discord_enabled=True)
    except RuntimeError as exc:
        if 'already running' not in str(exc):
            raise
        alerts = {'status': 'busy'}
    review = result.get('requires_review') or alerts.get('requires_review')
    return {**result, 'fantasy_alerts': alerts, 'requires_review': bool(review)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, help='Workspace with the saved Fantasy teams.')
    parser.add_argument('--market-workspace', type=Path, help='Workspace with the official market and PC forecasts.')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--tick', action='store_true', help='Refresh and capture saved teams near the official deadline.')
    mode.add_argument('--capture', action='store_true', help='Write comparisons for ready teams. The default is read-only.')
    mode.add_argument('--alerts', action='store_true',
                      help='Write the Discord moves post and lock reminder as preview files when due. Sends nothing.')
    mode.add_argument('--replay', type=Path, help='Verify and recompute one saved decision without the workspaces.')
    parser.add_argument('--discord', action='store_true',
                        help='With --tick, also send the moves post and lock reminder when due.')
    parser.add_argument('--env-file', type=Path, help='Dotenv file with the Discord webhook, for --discord.')
    args = parser.parse_args()
    if (args.discord or args.env_file) and not args.tick:
        parser.error('--discord and --env-file go with --tick.')
    if args.replay:
        result = replay_decision(args.replay)
    else:
        if not args.workspace:
            parser.error('--workspace is required unless replaying a decision.')
        market = args.market_workspace or args.workspace
        if args.alerts:
            from src.app_services.fantasy_alerts import run_alerts
            result = run_alerts(args.workspace, market)
        elif args.tick:
            result = poll(args.workspace, market, discord=args.discord, env_file=args.env_file)
        else:
            result = capture_saved_teams(args.workspace, market, save=args.capture)
    print(json.dumps(result, indent=2))
    return int(bool(result.get("requires_review")))


if __name__ == '__main__':
    raise SystemExit(main())
