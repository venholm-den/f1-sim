from copy import deepcopy

import pytest

from scripts.joint_forecasts import pooled
from scripts.joint_replay import estimates


def test_seed_pool_matches_codes_before_averaging():
    first = dict(drivers=[dict(code='A', points=9, price=8), dict(code='B', points=7, price=5)], constructors=[])
    second = deepcopy(first)
    second['drivers'].reverse()
    second['drivers'][1]['points'] = 11
    assert pooled([first, second])['drivers'][0] == dict(code='A',price=8,points=10,seed_points=[9,11])
    second['drivers'][0]['price'] = 6
    with pytest.raises(ValueError, match='drift'):
        pooled([first, second])


def test_only_current_week_uses_timed_simulation_and_future_has_no_current_score():
    quote = [dict(code='A',asset_id='a',asset_type='driver',price=8,season=2026,round=4,actual_points=90)]
    calendar = [dict(name=k,sprint=False) for k in ('Test','Next')]
    def market(points):
        return dict(drivers=[dict(code='A',points=points,price=8)], constructors=[])
    evidence = dict(year=2026,round=4,event='Test',timing='timed',control=market(9),combined=market(10))
    result = estimates(quote, [], calendar, evidence)
    assert result['control'][0]['drivers'][0]['points']==9
    assert result['combined'][0]['drivers'][0]['points']==10
    assert result['control'][1]==result['combined'][1]
    quote[0]['actual_points'] = -550
    assert result==estimates(quote, [], calendar, evidence)
    with pytest.raises(ValueError, match='origin'):
        estimates(quote, [], calendar, dict(evidence, round=5))
    with pytest.raises(ValueError, match='market'):
        estimates([dict(quote[0],price=12)], [], calendar, evidence)
    assert estimates(quote, [], calendar, dict(evidence,timing='stage_only'))==estimates(quote, [], calendar, None)
