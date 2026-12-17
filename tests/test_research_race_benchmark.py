import numpy as np
import pandas as pd
import pytest

from scripts.research_race_benchmark import score


def test_unclassified_drivers_count_for_probabilities_but_not_finish_error():
    frame = pd.DataFrame({
        'actual_position': pd.Series([1, *range(2, 11), pd.NA], dtype='Int64'),
        'avg_finish': [2, *range(2, 11), 1],
        'win_chance': [0.75] + [0] * 9 + [0.25],
        'podium_chance': [1] * 3 + [0] * 8,
        'points_chance': [1] * 11,
    })
    metrics = score(frame, np.array([False] * 10 + [True]))
    assert metrics['classified_finish_mae'] == pytest.approx(0.1)
    assert metrics['win_brier'] == pytest.approx(0.125 / 11)
    assert metrics['podium_brier'] == 0
    assert metrics['top10_brier'] == pytest.approx(1 / 11)
    assert metrics['threshold_rps'] == pytest.approx(1.125 / 33)


def test_reject_out_of_range_probability():
    frame = pd.DataFrame({'actual_position': [1], 'win_chance': [1.1]})
    with pytest.raises(ValueError, match='Invalid probabilities'):
        score(frame, np.array([False]))
