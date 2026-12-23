import json
from pathlib import Path

import pytest

from scripts import audit_fantasy_2026 as scorer


@pytest.fixture
def replay(monkeypatch):
    def asset(code):
        return dict(abbreviation=code, isActive=True, price=10, totalPoints=4,
                    raceResult={'R': dict(totalPoints=dict(points=4))})

    market = dict(drivers=list(map(asset, 'ABCDE')), constructors=list(map(asset, 'FG')))
    events = [dict(roundNumber=n, name=f'GP {n}') for n in range(1, 24)]
    source = dict(races=events, seasonResult=dict(raceResults={str(n): market for n in range(1, 24)}))
    monkeypatch.setattr(scorer, 'archive', lambda: source)
    rows = []
    for n in range(1, 24):
        def state(i):
            return dict(current=list('ABCDEFG') if i else [], bank=30 if i else 0,
                        free_transfers=3 if i > 1 else 2, used=[], played=i, rounds_left=23-i)

        lineup = dict(drivers=list('ABCDE'), constructors=list('FG'), chip=None, boost='A',
                      triple=None, penalty=0, transfers=0, transfers_in=[], transfers_out=[],
                      cost=70, budget=100, restores=False, next_bank=30,
                      next_free=state(n)['free_transfers'])
        rows.append(dict(policy='example', year=2026, round=n, event=f'GP {n}', start=state(n-1),
                         end=state(n), chip=None, lineup=lineup, net=32))
    return rows


def test_complete_replay(replay):
    assert scorer.audit(replay)[-1]['cumulative'] == 736
    with pytest.raises(ValueError, match='complete'):
        scorer.audit(replay[:-1])


@pytest.mark.parametrize('field, bad, message', [
    ('penalty', -10, 'transfers'), ('boost', 'G', 'multipliers'),
    ('drivers', list('AABCD'), 'roster'), ('next_bank', 31, 'funding'),
])
def test_invalid_lineup(replay, field, bad, message):
    replay[2]['lineup'][field] = bad
    with pytest.raises(ValueError, match=message):
        scorer.audit(replay)


@pytest.mark.parametrize('changes, message', [
    (dict(net=33), 'net score'), (dict(chip='limitless'), 'chip'),
    (dict(source='equal', timing='stage_only'), 'forecast timing'),
    (dict(held_boost='A'), 'carried boost'),
])
def test_invalid_decision(replay, changes, message):
    replay[0].update(changes)
    with pytest.raises(ValueError, match=message):
        scorer.audit(replay)


def test_archived_comparison():
    path = Path('outputs/hybrid_dynamic/r2/replay.json')
    if not path.exists() or not Path('data/fantasy_market/index.json').exists():
        pytest.skip('Requires the local replay and market capture')
    rows = json.loads(path.read_bytes())['decisions']
    for policy, expected in [('dynamic', 5359), ('consensus_3', 5362)]:
        ledger = scorer.audit([r for r in rows if r['year'] == 2026 and r['policy'] == policy])
        assert ledger[-1]['cumulative'] == expected
        assert {r['chip'] for r in ledger if r['chip']} == scorer.CHIPS
        assert sum(r['fee'] for r in ledger) == -10
        assert sum(r['fix_delta'] for r in ledger) == -14
