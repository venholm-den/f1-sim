"""Discord alerts for saved Fantasy teams: this week's moves, and a lock reminder.

Each weekend gets at most one moves post and one reminder. A receipt is
reserved before the network request, so a crash after Discord accepts a
message is flagged for review rather than posted twice. With Discord
disabled the message is written as a preview file and nothing is sent.
"""
from __future__ import annotations

from datetime import datetime, timedelta
import json
import os
from pathlib import Path

from src.app_services.fantasy_decisions import FREE, KEEP, teams_overview
from src.discord_post import delivery_state, post_files_to_discord, validate_message, validate_webhook_url
from src.fantasy_market import _atomic_json, _collection_lock, instant, utc_now

# Final pre-lock forecast stages. Once every compared team uses one, the moves are as good as they get.
FINAL_STAGES = {'FP3', 'SQ', 'FIA'}
# Post the moves anyway this long before lock, using whatever forecast exists.
MOVES_FALLBACK = timedelta(minutes=150)
# One hour gives the hourly runner a tick of its own for the reminder (at about
# T-58), apart from the moves post, which goes out with the final forecast.
REMINDER_LEAD = timedelta(hours=1)
EMBED_COLOUR = 0xFF1E3C


def _moves(option):
    if option['name'] == KEEP or not option['transfers_in']:
        return 'Keep' if option['boost'] is None else f"Keep · 2× {option['boost']}"
    return f"Out {', '.join(option['transfers_out'])} → In {', '.join(option['transfers_in'])} · 2× {option['boost']}"


def _points(value):
    return '—' if value is None else f"{value:+.1f} pts"


def _chance(value):
    return '—' if value is None else f"{value:.0%}"


def _stamp(value):
    """Discord renders this in each reader's own time zone."""
    return f"<t:{int(instant(value).timestamp())}:t>"


def moves_message(overview):
    event = overview['weekend']
    fields = []
    for team in overview['teams']:
        title = f"{team['slot']} · {team['name']}" if team.get('name') else team['slot']
        if not team.get('saved_at'):
            continue
        options = {option['name']: option for option in team['options']}
        best = options.get(team.get('suggested'))
        if not best:
            fields.append({'name': title, 'value': team.get('message') or 'Comparison not ready.'})
            continue
        lines = [f"**{_moves(best)}**"]
        if team.get('sprint_keep'):
            lines.append('Sprint weekend: hold the team, as the live policy does.')
        elif best['name'] != KEEP:
            gain = f"{_points(best['gain'])} vs Keep"
            # Older forecasts saved no simulation draws, so there is no chance to show.
            lines.append(gain if best['win'] is None else f"{gain} · {_chance(best['win'])} to beat Keep")
        free = options.get(FREE)
        if (not team.get('sprint_keep') and free and free['name'] != best['name']
                and free['transfers_in']):
            lines.append(f"Free-transfer option: {_moves(free)} ({_points(free['gain'])})")
        lines.append(f"Held: {' '.join(team['held'])} · bank ${team.get('bank') or 0:.1f}m · "
                     f"{team.get('free_transfers')} free · {team.get('primary_stage')} forecast")
        fields.append({'name': title, 'value': '\n'.join(lines)[:1024]})
    return {'content': '', 'embeds': [{
        'title': f"Fantasy moves · {event['event']}",
        'description': f"Team lock {_stamp(event['lock'])}. Enter any changes in the official game.",
        'color': EMBED_COLOUR, 'fields': fields}]}


def reminder_teams(overview, moves_posted_at):
    """Teams whose plan uses free transfers that still look unused.

    The app cannot see the official game, so a team counts as done once it has
    been saved again after the moves post.
    """
    due = []
    for team in overview['teams']:
        if not team.get('saved_at') or not team.get('free_transfers') or team.get('suggested') == KEEP:
            continue
        if moves_posted_at and instant(team['saved_at']) > instant(moves_posted_at):
            continue
        options = {option['name']: option for option in team['options']}
        free = options.get(FREE)
        if free and free['transfers_in'] and (free['gain'] or 0) > 0:
            due.append((team, free))
    return due


def reminder_message(overview, due):
    event = overview['weekend']
    lines = [f"Team lock {_stamp(event['lock'])} for {event['event']}. These teams have free transfers the plan uses:"]
    for team, free in due:
        title = f"{team['slot']} · {team['name']}" if team.get('name') else team['slot']
        lines.append(f"• **{title}**: {_moves(free)} ({_points(free['gain'])})")
    lines.append('Save the team again in Race Workbench after you make the change.')
    return {'content': '\n'.join(lines)[:2000], 'embeds': []}


def _send(folder, kind, message, discord_enabled, webhook_url):
    """Reserve, then send once. Returns the receipt."""
    receipt_path = folder / f'{kind}.json'
    if receipt_path.exists():
        receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
        if receipt.get('ok') or receipt.get('delivery_state') in {'sending', 'uncertain', 'failed'}:
            return {**receipt, 'skipped': True, 'requires_review': not receipt.get('ok')}
    validate_message(**message)
    if not discord_enabled:
        _atomic_json(folder / f'{kind}.preview.json', {'message': message, 'written_at': utc_now().isoformat()})
        return {'status': 'preview', 'delivery_state': 'preview'}
    webhook_url = webhook_url or os.getenv('FANTASY_DISCORD_WEBHOOK_URL') or os.getenv('DISCORD_WEBHOOK_URL', '')
    validate_webhook_url(webhook_url)
    attempted_at = utc_now().isoformat()
    _atomic_json(receipt_path, {'ok': False, 'delivery_state': 'sending', 'attempted_at': attempted_at})
    try:
        result = post_files_to_discord(webhook_url, message['content'], [], username='F1 Sim',
                                       embeds=message['embeds'] or None)
    except Exception:
        result = {'ok': False, 'status': 'network_exception'}
    receipt = {'ok': bool(result.get('ok')), 'status': result.get('status'),
               'delivery_state': delivery_state(result), 'attempted_at': attempted_at}
    if receipt['delivery_state'] == 'pending':
        # Nothing reached Discord, so the next tick may try again.
        receipt_path.unlink(missing_ok=True)
    else:
        _atomic_json(receipt_path, receipt)
    return receipt


def run_alerts(local, market_workspace, *, discord_enabled=False, webhook_url=None, now=None):
    """One scheduler tick: post this week's moves and the lock reminder when due."""
    now = now or utc_now()
    overview = teams_overview(local, market_workspace, now=now)
    event = overview['weekend']
    if not event or not event['open']:
        return {'status': 'no_open_weekend'}
    lock = instant(event['lock'])
    if now >= lock:
        return {'status': 'locked'}
    saved = [team for team in overview['teams'] if team.get('saved_at')]
    if not saved:
        return {'status': 'no_saved_teams'}
    folder = Path(local) / 'outputs/fantasy_decisions/alerts' / f"{event['season']}_{event['round']:02}_{lock:%Y%m%dT%H%M%S%z}"
    result = {'status': 'checked'}
    with _collection_lock(folder):
        compared = [team for team in saved if team['options']]
        final = compared and all(team.get('primary_stage') in FINAL_STAGES for team in compared)
        moves_path = folder / 'moves.json'
        if compared and (final or now >= lock - MOVES_FALLBACK):
            result['moves'] = _send(folder, 'moves', moves_message(overview), discord_enabled, webhook_url)
        if now >= lock - REMINDER_LEAD:
            moves = json.loads(moves_path.read_text(encoding='utf-8')) if moves_path.exists() else {}
            due = reminder_teams(overview, moves.get('attempted_at') if moves.get('ok') else None)
            if due:
                result['reminder'] = _send(folder, 'reminder', reminder_message(overview, due),
                                           discord_enabled, webhook_url)
    result['requires_review'] = any(item.get('requires_review') or item.get('delivery_state') in {'uncertain', 'failed'}
                                    for item in (result.get('moves'), result.get('reminder')) if item)
    return result
