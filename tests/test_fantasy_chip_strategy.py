from datetime import datetime, timedelta, timezone
import json

import pytest

from src.fantasy_chip_strategy import chip_strategy, final_fix_strategy, settle
from src.fantasy_season_policy import State, decide


HELD = list('ABCDEXY')
WEEK = dict(drivers=[dict(code=c, points=10, price=10) for c in 'ABCDEF'],
            constructors=[dict(code=c, points=20, price=10) for c in 'XY'])
POINTS = {a['code']: a['points'] for a in WEEK['drivers'] + WEEK['constructors']}
CLIPPED = {c: p + 3 for c, p in POINTS.items()}
DRAWS = {c: [10, 10] for c in 'ABCDEF'} | {'A': [20, 0], 'B': [0, 20]}


def options(report):
    return {a['chip']: a for a in report['alternatives']}


def test_score_matches_local_policy_and_unsupported_chips_are_marked():
    report = chip_strategy(WEEK, HELD, 3, 2, rounds_left=1, draws=DRAWS, clipped=CLIPPED)
    original = decide(**WEEK, state=State(tuple(HELD), 3, played=1),
                      rounds_left=1, draws=DRAWS, clipped=CLIPPED)
    assert report['recommended'] == original['chip']
    assert len(report['alternatives']) == 6
    for alt in original['alternatives']:
        assert options(report)[alt['chip']]['gain'] == alt['gain']
    assert options(report)['autopilot']['gain'] == 10
    assert settle(report, 'autopilot', POINTS | {'A': 0, 'B': 20})['net'] == 110
    assert settle(report, 'no_negative', POINTS, no_negative=CLIPPED)['net'] == 124
    with pytest.raises(ValueError):
        settle(report, 'no_negative', POINTS)
    triple = options(report)['triple_boost']['lineup']
    assert triple['boost'] != triple['triple']
    assert settle(report, 'triple_boost', POINTS)['net'] == 120
    json.dumps(report, allow_nan=False)


def test_draft_and_missing_evidence():
    report = chip_strategy(WEEK, [], 0, 2, played=0, rounds_left=20,
                           draws=DRAWS | {'A': [20]}, clipped={'A': 90})
    assert {a['chip'] for a in report['alternatives'] if a['available']} == {'triple_boost'}
    assert report['recommended'] is None
    advanced = settle(report, 'triple_boost', POINTS)['next_week']
    assert advanced['free_transfers'] == 2 and advanced['bank'] == 30
    again = chip_strategy(WEEK, **advanced)
    assert options(again)['triple_boost']['reason'] == 'already_used'
    with pytest.raises(ValueError):
        settle(again, 'triple_boost', POINTS)


@pytest.mark.parametrize('free', [0, 1, 2, 3])
def test_transfer_costs_restore_and_rollover(free):
    week = dict(WEEK, drivers=WEEK['drivers'] + [
        dict(code='G', points=60, price=10), dict(code='H', points=70, price=10),
        dict(code='I', points=90, price=90)])
    report = chip_strategy(week, HELD, 2, free, rounds_left=5)
    actual = POINTS | dict(G=60, H=70, I=90)
    assert report['baseline']['penalty'] == -10 * max(0, 2 - free)
    assert report['baseline']['next_free'] == 2 + int(free == 3)
    wc = settle(report, 'wildcard', actual)
    assert {'G','H'} <= set(wc['next_week']['current'])
    assert wc['next_week']['free_transfers'] == 2
    assert wc['net'] == report['baseline']['expected_net'] - report['baseline']['penalty']
    assert 'I' in options(report)['limitless']['lineup']['drivers']
    next_week = settle(report, 'limitless', actual)['next_week']
    assert next_week['current'] == HELD and next_week['bank'] == 2 and next_week['free_transfers'] == 2


def test_post_qualifying_swap_scores_only_remaining_and_reverts():
    report = chip_strategy(WEEK, HELD, 0, 2, rounds_left=3)
    now = datetime(2026, 5, 2, tzinfo=timezone.utc)
    clocks = dict(qualifying_end=now, forecast_at=now, as_of=now, race_start=now+timedelta(days=1))
    prices = {c: 10 for c in 'ABCDEF'}
    remaining = {c: 2 for c in prices} | dict(A=-8, F=20)
    fix = final_fix_strategy(report, prices, remaining, **clocks)
    assert fix['boost'] == 'F' and fix['expected_gain_remaining'] == 56
    assert final_fix_strategy(report, prices | {'F': 11}, remaining, **clocks) is None
    assert final_fix_strategy(report, prices, remaining, locked_chip='triple_boost', **clocks) is None
    with pytest.raises(ValueError):
        final_fix_strategy(report, prices, remaining, **(clocks | {'race_start': now}))
    result = settle(report, None, POINTS, fix=fix, remaining_actual={'A': -5, 'F': 3})
    assert result['net'] == 116
    assert result['next_week']['current'] == HELD
    assert result['next_week']['used'] == ['final_fix']
    with pytest.raises(ValueError):
        settle(report, 'wildcard', POINTS, fix=fix, remaining_actual=remaining)


def test_autopilot_bounded_shared_sample_and_full_run_validation():
    draws = {c: v * 50000 for c, v in DRAWS.items()}
    report = chip_strategy(WEEK, HELD, 3, 2, rounds_left=1, draws=draws)
    assert report['autopilot_draws'] == 1024
    assert report == chip_strategy(WEEK, HELD, 3, 2, rounds_left=1, draws=draws)
    assert options(report)['autopilot']['gain'] == pytest.approx(10, abs=1)
    draws['A'][-1] += 10000
    bad = chip_strategy(WEEK, HELD, 3, 2, rounds_left=1, draws=draws)
    assert not options(bad)['autopilot']['available']
