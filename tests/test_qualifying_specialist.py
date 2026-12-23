import numpy as np
import pandas as pd
import pytest

from src.qualifying_specialist import History, conservative_order, predict


def race(n=20):
    q = np.arange(1, n+1)
    return pd.DataFrame(dict(grid_position=q, avg_finish=q, podium_chance=3/n, dnf_chance=.15,
                             actual_position=np.roll(q, 2)), index=pd.Index(q, name='Driver'))


def test_walk_forward_rejects_future_history():
    data = race()
    with pytest.raises(ValueError, match='strictly earlier'):
        predict((2025,1), data, data.grid_position, {(2025,1):data})
    with pytest.raises(ValueError, match='twenty'):
        predict((2025,1), data, data.grid_position, {})


def test_field_change_and_labels_excluded():
    prior = {(2024,i):race() for i in range(1, 23)}
    current = race(22)
    result = predict((2025,1), current.drop(columns='actual_position'), current.grid_position, prior)
    assert result.podium_chance.sum() == pytest.approx(3.)
    assert result.avg_finish.between(1, 22).all()
    assert result.dnf_chance.eq(.15).all()
    changed = current.assign(actual_position=0)
    pd.testing.assert_frame_equal(result, predict((2025,1), changed, changed.grid_position, prior))


def test_invalid_training_roster():
    data = race()
    with pytest.raises(ValueError, match='numeric result'):
        History().observe((2025,1), data.assign(actual_position=1))
    with pytest.raises(ValueError, match='qualifying order'):
        History().observe((2025,1), data.assign(grid_position=1))


def test_ranking_shrinkage():
    q = race().grid_position
    finish = q.astype(float)
    finish.iloc[:2] = [2.1, 1.5]
    assert finish.rank().iloc[0] == 2
    assert conservative_order(finish, q).iloc[0] == 1
