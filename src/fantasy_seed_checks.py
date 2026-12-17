"""Independent simulation checks for pre-lock recommendations, with no market or network access."""
from __future__ import annotations

import hashlib
import json
import math

from src.fantasy import add_constructor_fantasy_points, add_simulated_fantasy_points
from src.simulate import simulate_races
from src.sprint import add_sprints, simulate_sprints

SEED_FILE = 'fantasy_seed_checks.json'


def seed_projections(features, primary_seed, simulations, race_options, sprint_options, scoring, pit_points):
    """Retain only asset means. Use identical features, grids and scoring for each replicate."""
    count = min(5000, simulations // 10)
    if count < 500:
        raise ValueError('Seed checks require at least 5000 primary simulations.')
    records = []
    for offset in (1, 2, 3):
        seed = (int(primary_seed) + offset) % (2**32)
        _, _, draws = simulate_races(features, n_sims=count, seed=seed, **race_options)
        if sprint_options is not None:
            sprint = simulate_sprints(features, count, seed, **sprint_options)
            draws = add_sprints(draws, sprint)
        scored = add_simulated_fantasy_points(draws, scoring)
        teams = add_constructor_fantasy_points(scored, scoring, pit_points)
        records.append(dict(seed=seed,
                            drivers=scored.groupby('Driver').fantasy_points.mean().to_dict(),
                            constructors=teams.groupby('Team').constructor_fantasy_points.mean().to_dict()))
    return dict(version=1, primary_seed=int(primary_seed), simulations=count,
                sprint=sprint_options is not None, records=records)


def load_seed_checks(path, checksum, projection):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != checksum:
        raise ValueError('Seed evidence checksum changed.')
    payload = json.loads(raw)
    config = projection['forecast_settings']['run']
    records = payload['records']
    if (payload['version'] != 1 or payload['primary_seed'] != config['random_seed']
            or payload['sprint'] != projection['includes_sprint_points']
            or payload['simulations'] != min(5000, config['n_sims']//10)
            or payload['simulations'] < 500 or len(records) != 3
            or [r['seed'] for r in records] != [(payload['primary_seed'] + i) % (2**32) for i in (1, 2, 3)]):
        raise ValueError('Invalid simulation seed or session evidence.')
    pools = {}
    for record in records:
        pool = {}
        for kind, key in [('drivers', 'code'), ('constructors', 'team')]:
            values = record[kind]
            if (set(values) != {a[key] for a in projection[kind]}
                    or not all(math.isfinite(v) for v in values.values())):
                raise ValueError('Incomplete replicate roster.')
            pool[kind] = [{**asset, 'points':values[asset[key]]} for asset in projection[kind]]
        pools[record['seed']] = pool
    return pools, payload['simulations']
