"""Regression tests for the reconstructed cohort only."""
from copy import deepcopy

import pytest

from scripts.expanded_history import held_plan
from src.model_config import fantasy_scoring_for_season


def field(rnd):
    return [dict(round=rnd, asset_type=kind, asset_id=str(i), code=f'{kind[0]}{i}',
                 name=f'{kind}{i}', is_active='true', price=5.+i,
                 actual_points=i, points_status='completed')
            for kind, n in [('driver', 6), ('constructor', 3)] for i in range(n)]


def test_hold_uses_prior_price_and_earlier_scores_only():
    rules = fantasy_scoring_for_season(2026)['team']
    market = {i:field(i) for i in range(1,5)}
    original = held_plan(market,4,rules)
    changed = deepcopy(market)
    for n in (3,4):
        for row in changed[n]:
            row['actual_points'] = 500 if row['code']=='d0' else -500
    changed[4] = []
    assert original == held_plan(changed,4,rules)
    assert 'd0' not in original['current']
    assert original['held_boost']=='d5'
    assert len(original['current'])==7
    changed[2][0]['actual_points'] = 100
    assert held_plan(changed,4,rules)['held_boost']=='d0'


def test_opening_draft_never_uses_first_race_scores():
    rules = fantasy_scoring_for_season(2026)['team']
    first = field(1)
    first[0]['actual_points']=500
    assert held_plan({1:first},2,rules)['held_boost']=='d5'
    with pytest.raises(ValueError, match='No previous'):
        held_plan({1:first},1,rules)


def test_reject_mislabelled_history():
    rules = fantasy_scoring_for_season(2026)['team']
    with pytest.raises(ValueError, match='crossed'):
        held_plan({1:field(3),2:field(2)},3,rules)
    with pytest.raises(ValueError, match='Invalid prior'):
        held_plan({1:field(3)},2,rules)
