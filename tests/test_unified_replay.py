import json

import pytest

from scripts.unified_replay import archive, choose, digest, form, future_gains, settle
from src.fantasy_season_policy import CHIPS


def test_archive_requires_hash_and_unique_round(tmp_path):
    forecasts = tmp_path/'forecasts.json'
    forecasts.write_text(json.dumps([dict(year=2026, round=1)] * 2))
    manifest = tmp_path/'protocol.json'
    manifest.write_text(json.dumps(dict(forecasts='wrong')))
    with pytest.raises(ValueError, match='Unverified'):
        archive(tmp_path)
    manifest.write_text(json.dumps(dict(forecasts=digest(forecasts))))
    with pytest.raises(ValueError, match='Duplicate'):
        archive(tmp_path)


def market():
    return [dict(code=c, asset_type='driver' if i<6 else 'constructor',
                 season=2025, round=2, asset_id=c, price=10.) for i,c in enumerate('ABCDEFXY')]


def test_rolling_executes_only_opening_step_and_carries_cash():
    quote = market()
    event = dict(name='A', sprint=False)
    reference = form(quote, [], event)
    week = reference[0]
    weeks = [dict(week, round=n) for n in (2, 3, 4)]
    state = dict(current=list('ABCDEXY'), bank=5., free_transfers=2, played=1, rounds_left=3,
                 used=sorted(CHIPS))
    report, row = choose(weeks, state, [], {}, reference, [{}, {}], {})
    assert len(row['rolling_steps']) == 3
    first = row['rolling_steps'][0]
    result = settle(report, None, {a['code']: 1 for a in quote})
    after = result['next_week']
    assert set(after['current']) == set(first['assets'])
    assert after['free_transfers'] == first['next_free'] == 3
    assert after['bank'] == first['bank'] == 5.
    assert result['net'] == 8
    assert after['rounds_left'] == 2


def test_forced_exit_keeps_transfer_cost_and_does_not_reset():
    reference = form(market(), [], dict(name='A', sprint=False))
    state = dict(current=list('ABCDZXY'), bank=2., free_transfers=0, played=2,
                 rounds_left=1, used=sorted(CHIPS))
    report, row = choose([reference[0]], state, [], {'Z': 9.}, reference, [], {})
    assert row['missing'] == ['Z']
    assert report['baseline']['transfers_out'] == ['Z']
    assert report['baseline']['next_bank'] == 1.
    assert report['baseline']['penalty'] == -10


def test_future_opportunities_ignore_future_scores_and_quotes():
    quote = market()
    event = dict(name='A', sprint=False)
    week = form(quote, [], event)[0]
    events = {1:event, 2:event, 3:event}
    before = future_gains(quote, [], events, 2, week)
    events[3] = dict(event, prices={'A':1000}, result=123)
    assert future_gains(quote, [], events, 2, week) == before
