from copy import deepcopy

import pytest

from scripts.dynamic_chips import view
from src.fantasy_chip_calendar import plan_calendar, schedule


def test_shared_round_assignment_and_ties():
    opportunities = [{'wildcard':8,'limitless':9}, {'limitless':30,'wildcard':2}]
    assert schedule(opportunities) == dict(total=38, chips=['wildcard','limitless'])
    assert schedule(opportunities, ['limitless']) == dict(total=8, chips=['wildcard',None])
    assert schedule([{'triple_boost':2}]*2)['chips'] == [None,'triple_boost']
    assert schedule([{'limitless':-1}])['chips'] == [None]


def test_final_fix_never_executes_at_prelock_and_hurdle_accounts_for_slots():
    report = dict(used=[], played=2, rounds_left=2, alternatives=[])
    plan = plan_calendar(report, [{'final_fix':12,'limitless':10}])
    assert plan['chips'] == ['final_fix','limitless']
    assert plan['recommended'] is None and plan['post_q_hurdle']==2
    assert plan_calendar(dict(report,played=0), [{}])['post_q_hurdle'] is None
    assert plan_calendar(dict(report,used=['final_fix']), [{}])['post_q_hurdle'] is None
    report['alternatives'] = [dict(chip='wildcard', available=True, gain=50)]
    assert plan_calendar(report, [{}])['post_q_hurdle'] is None
    with pytest.raises(ValueError):
        plan_calendar(report, [])


def test_reject_bad_inputs():
    for gains in [{'wildcard':float('nan')}, {'unknown':23}]:
        with pytest.raises(ValueError):
            schedule([gains])
    with pytest.raises(ValueError):
        schedule([], ['wildcard','wildcard'])


def test_only_current_prices_and_prior_outcomes_in_projection():
    quote = [dict(code=c, asset_type='driver' if i<5 else 'constructor',
                  season=2025, round=1, asset_id=c, price=10.) for i,c in enumerate('ABCDEXY')]
    state = dict(current=[], played=0, free_transfers=2, rounds_left=8, used=[], bank=0.)
    event = dict(name='Later', sprint=True)
    before = view(quote, [], event, state, {})
    modified = deepcopy(quote)
    for row in modified:
        row.update(actual_points=400, qualifying_points=700, price_change=10, sprint_points=-4)
    assert view(modified, [], dict(event, results=123), state, {}) == before
