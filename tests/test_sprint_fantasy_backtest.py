from types import SimpleNamespace

import pandas as pd

from scripts.sprint_fantasy_backtest import eligible_market, pairs, summarize
from src.app_services.fantasy_decisions import FREE, PAID_ALLOWED, review_lineups


def test_market_uses_driver_team_at_fp1_to_resolve_duplicate_codes():
    fp1 = SimpleNamespace(results=pd.DataFrame(
        {'Abbreviation': ['LAW', 'VER'], 'TeamName': ['Racing Bulls', 'Red Bull Racing']}))
    base = {'price': 12., 'actual_points': 4., 'points_status': 'completed'}
    archive = [
        {**base, 'asset_type': 'driver', 'code': 'LAW', 'team': 'RED', 'price': 18.},
        {**base, 'asset_type': 'driver', 'code': 'LAW', 'team': 'VRB'},
        {**base, 'asset_type': 'driver', 'code': 'VER', 'team': 'RED'},
        {**base, 'asset_type': 'constructor', 'code': 'RED'},
        {**base, 'asset_type': 'constructor', 'code': 'VRB'},
    ]
    market = eligible_market(fp1, archive)
    assert next(row for row in market if row['code'] == 'LAW')['price'] == 12.
    assert next(row for row in market if row['code'] == 'RED')['name'] == 'Red Bull Racing'


def test_sprint_score_pairs_charge_the_extra_transfer_and_boost():
    actual = {'A': 10., 'B': 14.}
    fp1 = {'assets': ['A'], 'boost': 'A', 'transfer_penalty': 0.}
    sq = {'assets': ['B'], 'boost': 'B', 'transfer_penalty': -10.}
    lineups = []
    for free in range(4):
        for stage, lineup in [('FP1', fp1), ('SQ', sq)]:
            scores = review_lineups({'Keep': fp1, FREE: fp1, PAID_ALLOWED: lineup}, actual, 2)
            lineups.extend({**selection, **scores[policy], 'stage': stage, 'policy': policy,
                            'free_transfers': free}
                           for policy, selection in [(FREE, fp1), (PAID_ALLOWED, lineup)])
    table = pairs([{'year': 2026, 'round': 17, 'event': 'Singapore Grand Prix', 'lineups': lineups}])
    paid = table[(table.policy == PAID_ALLOWED) & (table.free_transfers == 2)].iloc[0]
    assert (paid.fp1_net, paid.sq_net, paid.sq_minus_fp1, paid.sq_penalty_delta) == (20., 18., -2., -10.)
    summary = next(row for row in summarize(table) if row['policy'] == PAID_ALLOWED and row['free_transfers'] == 2)
    assert (summary['wins'], summary['losses'], summary['mean_sq_minus_fp1']) == (0, 1, -2.)
