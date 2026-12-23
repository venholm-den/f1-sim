import pytest

from scripts.weight55 import estimate


def fit(history, policy='weight_recent', code='A'):
    return estimate(history, (2026, 3), 'China', code, policy)


def test_cold_start_and_no_signal():
    assert fit([]) == .5
    assert fit([((2026, 1), 'China', {'A': (0., 0.)})]) == .5


def test_disallow_target_and_future():
    with pytest.raises(ValueError, match='overlaps'):
        fit([((2026, 3), 'China', {'A': (1., 0.)})])


def test_matching_venue_and_recency_pull_in_opposite_directions():
    prior = [((2025, 1), 'China', {'A': (1., 1.)}),
             ((2026, 1), 'Australia', {'A': (1., 0.)})]
    assert fit(prior, 'weight_venue') > .5 > fit(prior)


def test_asset_shrinkage_and_missing_asset():
    prior = [((2025, 1), 'China', {'A': (1., 1.), 'B': (1., 0.)})]
    assert .5 < fit(prior, 'weight_asset') < 1
    assert fit(prior, 'weight_asset', 'C') == .5
    assert 0 < fit(prior, 'weight_asset', 'B') < .5


def test_clipped_weights():
    for direction, expected in [(-1, 0), (1, 1)]:
        assert fit([((2025, 1), 'China', {'A': (1., direction * 500.)})]) == expected
