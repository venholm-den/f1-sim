import numpy as np
import pandas as pd
import pytest

from scripts.q_grid_calibration import LIMITS, PROBS, fit, predict, scores, validate


def event(n=20):
    pos = np.arange(1, n + 1)
    return pd.DataFrame(dict(year=2021, round=1, split='development', Driver=pos,
                             grid_position=pos, actual_position=pos, actual_dnf=pos > 18,
                             avg_finish=pos[::-1], dnf_chance=.05,
                             **{p:k/n for p, k in zip(PROBS, LIMITS)}))


def test_fit_freezes_and_forecasts_without_outcomes():
    development = pd.concat([event().assign(round=i) for i in range(1, 23)])
    model = fit(development)
    assert model['finish_weight'] == 1 and model['probability_weight'] == 1
    assert model['shift'] == pytest.approx(.05)
    for n in (19, 20, 22):
        race = event(n).drop(columns=['actual_position', 'actual_dnf'])
        finish, probs, dnf = predict(race, **model)
        np.testing.assert_allclose(probs.sum(axis=0), LIMITS)
        assert (np.diff(probs, axis=1) >= 0).all()
        np.testing.assert_allclose(finish, race.grid_position)
        np.testing.assert_allclose(dnf, .1)
        with pytest.raises(ValueError, match='qualifying order'):
            predict(race.iloc[::-1], **model)


def test_cutoff_and_missing_outcomes():
    with pytest.raises(ValueError, match='cutoff'):
        fit(event().assign(year=2025))
    with pytest.raises(ValueError, match='Incomplete'):
        validate(event().assign(actual_position=2))
    with pytest.raises(ValueError, match='Invalid archived'):
        validate(event().assign(podium_chance=.75))
    p = np.zeros((2, 3))
    result = scores((np.arange(2), p, [.8, .9]), np.arange(2), p, np.array([1., np.nan]))
    assert result['dnf_brier'] == pytest.approx(.04)
