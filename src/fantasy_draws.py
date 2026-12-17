"""Keep each asset's Fantasy points aligned to the same simulated weekend."""
from __future__ import annotations

import hashlib
from io import BytesIO
from zipfile import BadZipFile

import numpy as np


FANTASY_DRAWS_FILE = 'fantasy_draws.npz'


def category_means(drivers, constructors):
    """Floor each scoring category, combining both drivers before flooring constructor categories."""
    categories = ['finish_fantasy_points', 'quali_fantasy_points', 'position_change_points',
                  'overtake_points', 'fastest_lap_points', 'dnf_penalty_points']
    if 'sprint_fantasy_points' in drivers:
        categories += ['sprint_change_points', 'sprint_penalty_points']
    if not set(categories + ['dotd_points']) <= set(drivers):
        return None
    # All remaining Sprint components are nonnegative under the supported scoring rules.
    negative = drivers[categories].clip(upper=0).sum(axis=1) + drivers.dotd_points.clip(upper=0)
    driver_means = (drivers.fantasy_points - negative).groupby(drivers.Driver).mean()
    teams = constructors.set_index(['sim_id', 'Team'])
    losses = drivers.groupby(['sim_id', 'Team'])[categories].sum().clip(upper=0).sum(axis=1)
    adjusted = (teams.constructor_fantasy_points - losses - teams.teamwork_points.clip(upper=0)
                - teams.pit_stop_points.clip(upper=0))
    if not np.isfinite(adjusted).all():
        raise ValueError('Constructor chip projections do not align.')
    return driver_means, adjusted.groupby(level='Team').mean()


def save_fantasy_draws(path, drivers, constructors):
    driver_scores = drivers.pivot(index='Driver', columns='sim_id', values='fantasy_points')
    team_scores = constructors.pivot(index='Team', columns='sim_id', values='constructor_fantasy_points')
    driver_points = driver_scores.to_numpy(dtype=float)
    team_points = team_scores.to_numpy(dtype=float)
    if (driver_scores.empty or team_scores.empty or not driver_scores.columns.equals(team_scores.columns)
            or not np.isfinite(driver_points).all() or not np.isfinite(team_points).all()):
        raise ValueError('Fantasy simulation draws must cover every asset in each shared simulation.')
    extra = {}
    means = category_means(drivers, constructors)
    if means is not None:
        extra['driver_no_negative'] = means[0].loc[driver_scores.index].to_numpy(dtype=float)
        extra['team_no_negative'] = means[1].loc[team_scores.index].to_numpy(dtype=float)
    np.savez_compressed(path, **extra, drivers=driver_scores.index.to_numpy(dtype=str), driver_points=driver_points,
                        constructors=team_scores.index.to_numpy(dtype=str), constructor_points=team_points)


def _asset_draws(names, values, assets, identity, sample_size):
    if (names.ndim != 1 or names.dtype.kind != 'U' or len(set(names)) != len(names)
            or values.shape != (len(names), sample_size) or values.dtype.kind != 'f'
            or not np.isfinite(values).all()):
        raise ValueError('Fantasy draws have invalid asset or simulation dimensions.')
    indexed = dict(zip(names, values))
    points = {}
    for asset in assets:
        draws = indexed[asset[identity]]
        if not np.isclose(draws.mean(), asset['points'], atol=1e-8, rtol=0):
            raise ValueError('Fantasy draws do not reproduce the frozen asset projection.')
        points[asset['code']] = draws
    return points


def compare_with_keep(path, checksum, projection, lineups, multiplier, *, n_sims=None):
    """Summarise net gains from matched simulations after boosts and transfer costs."""
    try:
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != checksum:
            return None
        with np.load(BytesIO(raw), allow_pickle=False) as record:
            driver_points = record['driver_points']
            sample_size = driver_points.shape[1] if driver_points.ndim == 2 else 0
            if sample_size == 0 or (n_sims is not None and n_sims != sample_size):
                return None
            drivers = _asset_draws(record['drivers'], driver_points, projection['drivers'], 'code', sample_size)
            constructors = _asset_draws(record['constructors'], record['constructor_points'],
                                        projection['constructors'], 'team', sample_size)
        if drivers.keys() & constructors.keys():
            return None
        points = {**drivers, **constructors}
        held = lineups['Keep']
        held_assets = set(held['assets'])
        chances = {}
        outcomes = {}
        for name, lineup in lineups.items():
            if name == 'Keep':
                continue
            # Cancel shared assets first. Apply the boost change and signed transfer cost to each draw.
            assets = set(lineup['assets'])
            delta = np.full(sample_size, lineup['transfer_penalty'] - held['transfer_penalty'], dtype=float)
            for code in sorted(assets - held_assets):
                delta += points[code]
            for code in sorted(held_assets - assets):
                delta -= points[code]
            if lineup['boost'] != held['boost']:
                if lineup['boost']:
                    delta += (multiplier - 1) * points[lineup['boost']]
                if held['boost']:
                    delta -= (multiplier - 1) * points[held['boost']]
            delta[np.abs(delta) <= 1e-9] = 0
            win = float(np.count_nonzero(delta > 0) / sample_size)
            tie = float(np.count_nonzero(delta == 0) / sample_size)
            loss = float(np.count_nonzero(delta < 0) / sample_size)
            p10, p90 = np.quantile(delta, [0.1, 0.9]).tolist()
            chances[name] = win
            outcomes[name] = {'win': win, 'tie': tie, 'loss': loss, 'p10': p10, 'p90': p90}
        return {'sample_size': sample_size, 'draws_sha256': checksum, 'win_chances': chances,
                'outcomes': outcomes}
    except (BadZipFile, EOFError, KeyError, OSError, TypeError, ValueError):
        return None
