from copy import deepcopy

import pytest

from scripts.fantasy_price_review import observations
from src.fantasy_prices import projected_prices


def market():
    return {n: [dict(season=2026, round=n, asset_id=str(i), asset_type='driver', code=str(i),
                     is_active='true', price=7 + i / 10 + n * 0.3, actual_points=i, price_change=0.3)
                for i in range(28)] for n in range(1, 10)}


def test_only_prior_results_and_observed_prices_enter_fit():
    data = market()
    quote = data[5]
    history = sum([data[n] for n in range(1, 5)], [])
    before = deepcopy(quote)
    prediction = projected_prices(quote, history, 1)
    assert quote == before
    assert prediction['1'] > quote[1]['price']
    for row in quote:
        del row['price_change'], row['actual_points']
    assert projected_prices(quote, history[::-1], 1) == prediction
    with pytest.raises(ValueError, match='History'):
        projected_prices(quote, history + quote, 1)


def test_sparse_data_falls_back_to_current_prices_and_rejects_ambiguous_quotes():
    data = market()
    quote = data[2]
    flat = {a['code']: a['price'] for a in quote}
    assert projected_prices(quote, data[1], 4) == flat
    assert projected_prices(quote, data[1], 0) == flat
    with pytest.raises(ValueError):
        projected_prices(quote + quote, data[1], 1)
    with pytest.raises(ValueError):
        projected_prices(quote, data[1], 5)


def test_future_quote_changes_target_only():
    data = market()
    first = next(observations(data))
    data[5][0]['price'] += 10
    second = next(observations(data))
    assert first.pop('actual') != second.pop('actual')
    assert first == second
