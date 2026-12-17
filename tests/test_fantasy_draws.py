from hashlib import sha256

import pandas as pd
import pytest

from src.fantasy_draws import compare_with_keep, save_fantasy_draws


def test_keep_win_chance_pairs_drivers_and_constructors_with_boosts_and_costs(tmp_path):
    # B and the new constructor move in opposite directions. Run IDs are deliberately out of order.
    driver = pd.DataFrame([
        (sim, code, score) for code, scores in {'A': [10, 10, 10, 10], 'B': [5, 10, 15, 30]}.items()
        for sim, score in enumerate(scores)
    ], columns=['sim_id', 'Driver', 'fantasy_points']).iloc[::-1]
    teams = pd.DataFrame([
        (sim, name, score) for name, scores in {'One': [30, 40, 10, 20], 'Two': [50, 45, 10, 0]}.items()
        for sim, score in enumerate(scores)
    ], columns=['sim_id', 'Team', 'constructor_fantasy_points'])
    path = tmp_path / 'draws.npz'
    save_fantasy_draws(path, driver, teams)
    digest = sha256(path.read_bytes()).hexdigest()
    projection = {'drivers': [{'code': 'A', 'points': 10.}, {'code': 'B', 'points': 15.}],
                  'constructors': [{'code': 'ONE', 'team': 'One', 'points': 25.},
                                   {'code': 'TWO', 'team': 'Two', 'points': 26.25}]}
    held = {'assets': ['A', 'ONE'], 'boost': 'A', 'transfer_penalty': 0}
    lineups = {
        'Keep': held,
        'Same lineup': {**held, 'assets': ['ONE', 'A']},
        'Free swap': {'assets': ['B', 'TWO'], 'boost': 'B', 'transfer_penalty': 0},
        'Paid swap': {'assets': ['B', 'TWO'], 'boost': 'B', 'transfer_penalty': -10},
    }
    # Net deltas are [10, 5, 10, 20] for the free move and [0, -5, 0, 10] for the paid move.
    result = compare_with_keep(path, digest, projection, lineups, 2, n_sims=4)
    assert result['sample_size'] == 4
    assert result['draws_sha256'] == digest
    assert result['win_chances'] == {'Same lineup': 0., 'Free swap': 1., 'Paid swap': .25}
    assert result['outcomes']['Same lineup'] == {'loss': 0., 'tie': 1., 'win': 0., 'p10': 0., 'p90': 0.}
    assert result['outcomes']['Free swap'] == pytest.approx(
        {'loss': 0., 'tie': 0., 'win': 1., 'p10': 6.5, 'p90': 17.})
    assert result['outcomes']['Paid swap'] == pytest.approx(
        {'loss': .25, 'tie': .5, 'win': .25, 'p10': -3.5, 'p90': 7.})
    assert compare_with_keep(path, digest, projection, lineups, 2, n_sims=5) is None
    projection['drivers'][0]['points'] += .1
    assert compare_with_keep(path, digest, projection, lineups, 2) is None
    path.write_bytes(b'changed')
    assert compare_with_keep(path, digest, projection, lineups, 2) is None
