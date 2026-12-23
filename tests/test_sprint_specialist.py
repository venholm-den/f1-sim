import pytest

from scripts.sprint_specialist import attribute, specialist


def inputs():
    asset = dict(price=12, code='AAA', points=15)
    origin = dict(year=2025, round=3, event='Test', stage='SQ', timing='timed',
                  cutoff_proxy='2025-04-01T11:00:00Z', format='Sprint', direct={'drivers': [asset]})
    quote = dict(season=2025, round=3, event='Test', price=12, code='AAA',
                 asset_id='A', asset_type='driver', actual_points=300, sprint_points=40)
    return origin, quote


def test_sprint_form_uses_only_prior_results_and_counts_sprint_once():
    origin, quote = inputs()
    previous = dict(quote, round=2, event='Other', actual_points=30, sprint_points=6)
    pool = specialist(origin, [quote], [previous])
    # GP mean of 12 and 24, Sprint mean of 3 and 6.
    assert pool['drivers'][0]['points'] == pytest.approx((30 + 18 + 4.5) / 3)
    assert specialist(origin, [dict(quote, actual_points=-99, sprint_points=-10)], [previous]) == pool
    assert origin['direct']['drivers'][0]['points'] == 15


@pytest.mark.parametrize('rnd', [3, 4])
def test_no_target_or_future_training(rnd):
    origin, quote = inputs()
    with pytest.raises(ValueError, match='cutoff'):
        specialist(origin, [quote], [dict(quote, round=rnd)])


def test_invalid_origin_and_market_rejected():
    origin, quote = inputs()
    with pytest.raises(ValueError, match='origin'):
        specialist(dict(origin, stage='Q'), [quote], [])
    with pytest.raises(ValueError, match='market'):
        specialist(origin, [dict(quote, round=2)], [])
    with pytest.raises(ValueError, match='Price'):
        specialist(origin, [dict(quote, price=10)], [])


def test_selection_boost_and_signed_fees_reconcile():
    keep = dict(assets=['A', 'C'], boost='A', net=40)
    pick = dict(assets=['A', 'B'], boost='B', net=60, penalty=-10)
    field = {code: dict(actual_points=points, projected=15, asset_type='driver', sprint_points=s)
             for code, points, s in [('A', 10, 2), ('B', 30, 5), ('C', 20, 4)]}
    totals, changes = attribute(pick, keep, field, 2)
    assert totals['selection'] == 10
    assert totals['boost_delta'] == 20
    assert totals['sprint'] == 4
    assert len(changes) == 3
    with pytest.raises(ValueError, match='attribution'):
        attribute(dict(pick, net=70), keep, field, 2)

