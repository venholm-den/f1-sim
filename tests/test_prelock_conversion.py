import pandas as pd
import pytest

from scripts.prelock_conversion import matched_events


def test_pair_weekends_with_sprint_grid_without_counting_seeds_as_races():
    event = dict(year=2026, round=2, event='Test', format='Sprint', timing='timed')
    race = pd.DataFrame([dict(**event, stage='FP1', loss=4-i, arm=arm)
                         for i, arm in enumerate(['control', 'combined'])])
    fantasy = pd.DataFrame([dict(**event, stage='SQ', seed=seed, arm=arm, policy='Free', net=10-i*j)
                            for j, seed in enumerate([42, 123, 777])
                            for i, arm in enumerate(['control', 'combined'])])
    result = matched_events(race, fantasy)
    assert len(result) == 1
    assert result.race_better.item() and result.fantasy_gain.item() == -1
    with pytest.raises(ValueError, match='Unpaired'):
        matched_events(race, fantasy.iloc[:-1])
    with pytest.raises(ValueError, match='common'):
        matched_events(race, fantasy.assign(timing='stage_only'))
