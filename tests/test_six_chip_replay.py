from copy import deepcopy

import pytest

from scripts.six_chip_replay import after_qualifying, estimates, outcomes


def asset(rnd):
    return dict(code='A', asset_type='driver', asset_id='1', price=10., season=2026,
                round=rnd, event='Test', actual_points=10., qualifying_points=3, race_points=7.,
                sprint_points=None, protection=4.)


def test_no_current_scores_in_prelock_estimate():
    quote = [asset(3)]
    prior = [{'A':asset(1)}, {'A':dict(asset(2), actual_points=20)}]
    event = dict(name='Test', sprint=False)
    projection = estimates(quote, prior, event)
    quote[0].update(qualifying_points=-50, race_points=500, actual_points=450)
    assert estimates(quote, prior, event) == projection
    week, draws, clipped = projection
    assert sum(draws['A']) / 2 == pytest.approx(week['drivers'][0]['points'])
    assert clipped['A'] > week['drivers'][0]['points']
    with pytest.raises(ValueError, match='crosses lock'):
        estimates(quote, prior + [{'A':quote[0]}], event)


def test_final_fix_uses_only_q_and_prior_race_form(monkeypatch):
    event = dict(sprint=False, start_times={'qualifying':'2026-03-01T12:00Z','race':'2026-03-02T12:00Z'})
    monkeypatch.setattr('scripts.six_chip_replay.final_fix_strategy',
                        lambda report, prices, remaining, **kw: remaining)
    def decision(a):
        return after_qualifying({'driver_codes':['A']},event,[a],[{'A':asset(1)}],{'A':10.})
    assert decision(asset(2)) == decision(dict(asset(2), race_points=700, actual_points=703))
    assert decision(asset(2)) != decision(dict(asset(2), qualifying_points=0))
    event['start_times']['race'] = '2026-03-01T13:00Z'
    assert decision(asset(2)) is None


def test_no_negative_reconciles_all_sessions_including_sprint():
    sessions = {session:{'totalPoints':dict(points=p, nnPoints=max(p,0))}
                for session,p in [('Q',3),('S',-4),('R',11)]}
    data = dict(drivers=[dict(id=1, raceResult=deepcopy(sessions))])
    payload = dict(seasonResult=dict(raceResults={'1':data}))
    assert outcomes(payload,1,[asset(1)])['A']['protection'] == 4
    with pytest.raises(ValueError, match='totals'):
        outcomes(payload,1,[dict(asset(1), actual_points=12)])


def test_sprint_reserve_releases_without_reusing_spent_chips():
    from scripts.six_chip_replay import reserved
    state = dict(used=['limitless'], rounds_left=4)
    assert reserved('save_both', dict(sprint=False), state) == {'triple_boost'}
    assert not reserved('save_both', dict(sprint=True), state)
    assert not reserved('save_both', dict(sprint=False), dict(state, rounds_left=3))
    assert not reserved('all', dict(sprint=False), state)
