from datetime import datetime, timedelta, timezone
import json

from src.app_services import fantasy_alerts as alerts

LOCK = datetime(2026, 11, 28, 16, tzinfo=timezone.utc)
WEBHOOK = 'https://discord.com/api/webhooks/1/test'


def option(name, inn=(), out=(), gain=0.0, win=None, boost='NOR'):
    return {'name': name, 'assets': [], 'boost': boost, 'transfers_in': list(inn), 'transfers_out': list(out),
            'transfer_penalty': 0, 'projected': 100 + gain, 'gain': gain, 'win': win, 'p10': None, 'p90': None}


def overview(stage='FP3', saved_at=LOCK - timedelta(days=1)):
    team = {'slot': 'T1', 'name': 'Main', 'saved_at': saved_at.isoformat(), 'held': ['NOR', 'BOR', 'MCL'],
            'held_boost': 'NOR', 'bank': 0.4, 'free_transfers': 2, 'primary_stage': stage,
            'suggested': alerts.FREE, 'options': [option('Keep'), option(alerts.FREE, ['RUS'], ['BOR'], 8.6, .68)]}
    return {'weekend': {'season': 2026, 'round': 22, 'event': 'Qatar Grand Prix', 'lock': LOCK.isoformat(),
                        'open': True},
            'teams': [team, {'slot': 'T2', 'saved_at': None, 'options': []}]}


def setup(monkeypatch, state):
    posts = []
    monkeypatch.setattr(alerts, 'teams_overview', lambda *_a, **_k: state['overview'])
    monkeypatch.setattr(alerts, 'utc_now', lambda: state['now'])

    def post(url, content, files, **kwargs):
        posts.append({'content': content, **kwargs})
        return state.get('response', {'ok': True, 'status': 204})
    monkeypatch.setattr(alerts, 'post_files_to_discord', post)
    return posts


def test_moves_wait_for_the_final_forecast_then_post_once(tmp_path, monkeypatch):
    state = {'overview': overview('FP2'), 'now': LOCK - timedelta(hours=5)}
    posts = setup(monkeypatch, state)
    run = lambda: alerts.run_alerts(tmp_path, tmp_path, discord_enabled=True, webhook_url=WEBHOOK, now=state['now'])
    assert 'moves' not in run()
    state['overview'] = overview('FP3')
    assert run()['moves']['ok'] is True
    assert run()['moves']['skipped'] is True
    assert len(posts) == 1
    embed = posts[0]['embeds'][0]
    assert embed['title'] == 'Fantasy moves · Qatar Grand Prix'
    assert [field['name'] for field in embed['fields']] == ['T1 · Main']
    assert 'Out BOR → In RUS' in embed['fields'][0]['value']
    assert '+8.6 pts vs Keep · 68% to beat Keep' in embed['fields'][0]['value']


def test_moves_fall_back_before_lock_and_reminder_skips_teams_saved_since(tmp_path, monkeypatch):
    state = {'overview': overview('FP2'), 'now': LOCK - timedelta(minutes=140)}
    posts = setup(monkeypatch, state)
    run = lambda: alerts.run_alerts(tmp_path, tmp_path, discord_enabled=True, webhook_url=WEBHOOK, now=state['now'])
    result = run()
    assert result['moves']['ok'] and 'reminder' not in result
    # The reminder gets an hourly tick of its own, apart from the moves post.
    state['now'] = LOCK - timedelta(minutes=110)
    assert 'reminder' not in run()
    state['now'] = LOCK - timedelta(minutes=58)
    state['overview'] = overview('FP2', saved_at=LOCK - timedelta(minutes=120))
    assert 'reminder' not in run()
    state['overview'] = overview('FP2')
    assert run()['reminder']['ok'] is True
    assert 'T1 · Main' in posts[-1]['content'] and 'Out BOR → In RUS' in posts[-1]['content']
    assert len(posts) == 2
    state['now'] = LOCK
    assert run() == {'status': 'locked'}


def test_preview_without_discord_and_retry_after_a_rejected_post(tmp_path, monkeypatch):
    state = {'overview': overview(), 'now': LOCK - timedelta(hours=3)}
    posts = setup(monkeypatch, state)
    result = alerts.run_alerts(tmp_path, tmp_path, now=state['now'])
    assert result['moves'] == {'status': 'preview', 'delivery_state': 'preview'} and not posts
    preview, = tmp_path.glob('outputs/fantasy_decisions/alerts/*/moves.preview.json')
    assert json.loads(preview.read_text())['message']['embeds'][0]['fields']
    state['response'] = {'ok': False, 'status': 500}
    run = lambda: alerts.run_alerts(tmp_path, tmp_path, discord_enabled=True, webhook_url=WEBHOOK, now=state['now'])
    assert run()['moves']['delivery_state'] == 'pending'
    state['response'] = {'ok': True, 'status': 204}
    assert run()['moves']['ok'] is True
    state['response'] = {'ok': False, 'status': 'url_error'}
    assert run()['moves']['skipped'] is True and len(posts) == 2


def test_moves_leave_out_a_missing_chance_and_hold_on_a_sprint_keep(tmp_path, monkeypatch):
    plain = overview()
    plain['teams'][0]['options'][1]['win'] = None
    message = alerts.moves_message(plain)['embeds'][0]['fields'][0]['value']
    assert '+8.6 pts vs Keep' in message and 'to beat Keep' not in message

    sprint = overview('SQ')
    sprint['weekend']['sprint'] = True
    sprint['teams'][0].update(suggested='Keep', sprint_keep=True)
    message = alerts.moves_message(sprint)['embeds'][0]['fields'][0]['value']
    assert message.startswith('**Keep · 2× NOR**') and 'Sprint weekend' in message
    assert 'Free-transfer option' not in message
    assert alerts.reminder_teams(sprint, None) == []
