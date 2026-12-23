from datetime import timedelta
import json

import pandas as pd
import pytest

from scripts.bahrain_rehearsal import (CUTOFF, DRIVERS, EVENT, LOCK, RESULTS_AT, YEAR,
                                        collect_market, fixture_game_rules, stage_fia_grid)
from src.app_services.grid_updates import forecast_grid_status, validate_grid_revision
from src.data_sources.fia_documents import build_fia_context
from src.sprint import FIA_SPRINT_GRID_SOURCE, SPRINT_GRID_FILE, official_sprint_grid, simulate_sprints


def test_verified_sprint_grid_and_penalties_are_scoped_and_available_as_of(tmp_path):
    published = CUTOFF - timedelta(minutes=15)
    observed = CUTOFF - timedelta(minutes=10)
    stage_fia_grid(tmp_path, published, observed)
    index = tmp_path/'data/fia_documents/fia_document_index.csv'

    def at(stamp):
        return build_fia_context(YEAR, EVENT, path=str(index), cutoff=stamp.isoformat(), safe_asof=True)

    assert at(observed - timedelta(seconds=1))['sprint_grid'].empty
    tables = at(CUTOFF)
    assert tables['official_grid'].empty and tables['penalties'].empty
    grid = official_sprint_grid(tables, DRIVERS, CUTOFF, LOCK)
    assert grid['source'] == FIA_SPRINT_GRID_SOURCE
    assert grid['positions']['D01'] == 6
    assert grid['positions']['D22'] == 22
    assert grid['published_positions']['D22'] == 0
    assert grid['pit_lane_starts'] == ['D22']
    assert {row['penalty_type'] for row in grid['penalties']} == {'grid_drop', 'pit_lane'}
    assert official_sprint_grid(tables, DRIVERS, LOCK, LOCK) is None
    assert official_sprint_grid(tables, DRIVERS[:-1], CUTOFF, LOCK) is None
    assert official_sprint_grid(tables, DRIVERS, CUTOFF, None) is None

    frame = pd.read_csv(index)
    later = CUTOFF + timedelta(minutes=1)
    decision = frame[frame.penalty_type.eq('grid_drop')].iloc[0].to_dict()
    decision.update(doc_number='Doc 31', document_title='Infringement - Car 1', session='SQ',
                    published_at=later.isoformat(), first_seen_at_utc=later.isoformat())
    pd.concat([frame, pd.DataFrame([decision])], ignore_index=True).to_csv(index, index=False)
    assert not at(CUTOFF)['sprint_grid'].empty
    assert at(later)['sprint_grid'].empty

    recalled = frame[frame.driver.eq('D01') & frame.status.eq('verified_grid')].iloc[0].to_dict()
    recalled.update(status='recalled', first_seen_at_utc=later.isoformat())
    pd.concat([frame, pd.DataFrame([recalled])], ignore_index=True).to_csv(index, index=False)
    assert not at(CUTOFF)['sprint_grid'].empty
    assert at(later)['sprint_grid'].empty


def test_sprint_revision_requires_resimulating_and_stops_at_fantasy_lock(tmp_path):
    stage_fia_grid(tmp_path, CUTOFF - timedelta(minutes=12), CUTOFF - timedelta(minutes=10))
    collect_market(tmp_path, CUTOFF - timedelta(minutes=5))
    context = {'year': YEAR, 'event': EVENT, 'round': 1, 'session': 'SQ', 'sprint_weekend': True,
               'race_start_utc': RESULTS_AT.isoformat()}
    frozen = tmp_path/'run/frozen'
    frozen.mkdir(parents=True)
    pd.DataFrame({'Driver': DRIVERS, 'grid_position': range(1, 23)}).to_csv(frozen/'features.csv', index=False)
    path = frozen/SPRINT_GRID_FILE
    path.write_text(json.dumps({'source': 'sprint_qualifying_classification', 'positions': dict(zip(DRIVERS, range(1, 23)))}))
    with fixture_game_rules(lambda: CUTOFF):
        revision = forecast_grid_status(tmp_path, frozen.parent, context, cutoff=CUTOFF.isoformat())
        assert revision['status'] == 'grid_update_available' and revision['scope'] == 'sprint'
        assert revision['positions']['D01'] == 6 and any(row['pit_lane_start'] for row in revision['changes'])
        with pytest.raises(ValueError, match='does not match'):
            validate_grid_revision(frozen.parent, revision)
        path.write_text(json.dumps(revision['official_sprint_grid']))
        validate_grid_revision(frozen.parent, revision)
        assert forecast_grid_status(tmp_path, frozen.parent, context, cutoff=CUTOFF.isoformat())['status'] == 'current_grid'
        assert not forecast_grid_status(tmp_path, frozen.parent, context, cutoff=LOCK.isoformat())['refresh_allowed']


def test_sprint_simulation_uses_fia_start_slots_for_fantasy_without_double_charging_penalties():
    features = pd.DataFrame({'Driver': ['A', 'B', 'C'], 'Team': ['One', 'One', 'Two'],
                             'grid_position': [1, 2, 3], 'estimated_race_laps': 57})
    draws = simulate_sprints(features, 300, 42, fia_grid={'A': 2, 'B': 1, 'C': 0})
    assert draws.groupby('Driver').sprint_grid_position.unique().map(tuple).to_dict() == {
        'A': (2,), 'B': (1,), 'C': (3,),
    }
    assert (draws.sprint_grid_position - draws.sprint_position).eq(draws.sprint_positions_gained).all()
