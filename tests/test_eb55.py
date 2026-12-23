import pytest

from scripts.eb55 import fit, posterior, project


def test_rookie_price_prior_and_shrinkage():
    prices = {i: float(i) for i in range(6)}
    samples = {i: [(1., i-1), (1., i+1)] if i else [] for i in prices}
    prior, k = fit(prices, samples, False)
    estimates = posterior(prior, samples, k)
    assert estimates[0] == prior[0]
    assert 1 <= k <= 20
    assert prior[5] < estimates[5] < 5


def test_no_same_round_observations():
    asset = dict(season=2026, round=2, asset_type='driver')
    with pytest.raises(ValueError, match='lock'):
        project('eb_plain', [asset], [{'A': asset}], False)


@pytest.mark.parametrize('policy', ['eb_plain', 'eb_robust', 'eb_season'])
def test_sprint_projection_uses_past_format_only(policy):
    assets = [dict(season=2026, round=1, code=i, asset_id=i, asset_type='driver', price=i+1)
              for i in range(6)]
    history = [{a['code']: dict(a, season=2025, round=n, actual_points=10*n,
                                sprint_points=None if n == 1 else 10) for a in assets} for n in (1,2)]
    assert project(policy, assets, history, False)[0] == pytest.approx(10)
    assert project(policy, assets, history, True)[0] == pytest.approx(20)
