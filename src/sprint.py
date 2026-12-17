"""Sprint races for sprint weekends (opt-in candidate sprint_v1).

The established run simulates the Grand Prix only, so Fantasy projections
leave out sprint points on sprint weekends. This draws a short race per sim
from the same driver features: about 100 km, no pit stops or tyre-wear
penalty, a separate Sprint grid, and race noise and retirement risk
scaled to the shorter distance. Sprint points go 8-1 to the top eight.

Stated assumptions, not fitted values: an FP1 estimate is available when a
complete SQ classification is unavailable, noise scales with the square
root of distance, and fastest lap uses pace with a one-lap noise draw.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from fastf1.exceptions import DataNotLoadedError

VERSION = 'sprint_v1'

SPRINT_POINTS = {1: 8, 2: 7, 3: 6, 4: 5, 5: 4, 6: 3, 7: 2, 8: 1}

# Separate stream so the race simulation's random sequence is untouched.
_STREAM = 7523
SPRINT_GRID_FILE = 'sprint_grid.json'
SQ_GRID_SOURCE = 'sprint_qualifying_classification'
FP1_GRID_SOURCE = 'estimated_fp1_grid'
FIA_SPRINT_GRID_SOURCE = 'fia_sprint_starting_grid'


def complete_sprint_grid(positions, roster) -> bool:
    """Require one positive, contiguous rank per projected driver."""
    return (isinstance(positions, dict) and len(positions) >= 2
            and set(positions) == set(roster)
            and all(type(rank) is int for rank in positions.values())
            and sorted(positions.values()) == list(range(1, len(positions) + 1)))


def fia_sprint_positions(published, roster):
    """Keep numbered FIA slots and place pit-lane starters after the last numbered car."""
    if (not isinstance(published, dict) or len(published) < 2 or set(published) != set(roster)
            or any(type(rank) is not int or not 0 <= rank <= len(published) for rank in published.values())):
        raise ValueError('FIA Sprint grid must cover the complete roster without withdrawals.')
    numbered = {code: rank for code, rank in published.items() if rank > 0}
    if not numbered or len(set(numbered.values())) != len(numbered):
        raise ValueError('FIA Sprint grid must have unique numbered slots.')
    pit_lane = sorted(published.keys() - numbered.keys())
    effective = {**numbered, **dict(zip(pit_lane, range(max(numbered.values()) + 1,
                                                       max(numbered.values()) + 1 + len(pit_lane))))}
    return effective, pit_lane


def official_sprint_grid(fia_context, roster, cutoff, lock):
    """Build Sprint-only evidence from a complete FIA publication available before game lock."""
    from src.data_sources.fia_documents import is_official_fia_url
    from src.data_sources.fia_extraction import published_utc
    from src.fantasy_market import instant

    cutoff, lock = instant(cutoff), instant(lock)
    grid = fia_context.get('sprint_grid', pd.DataFrame())
    if grid.empty or not cutoff or not lock or cutoff >= lock:
        return None
    if grid.Driver.duplicated().any() or grid['fia_withdrawn'].any():
        return None
    published = dict(zip(grid.Driver, grid.fia_grid_position.astype(int)))
    document = grid.iloc[0]
    published_at = published_utc(document.published_at)
    first_seen = pd.to_datetime(grid.first_seen_at_utc, utc=True, errors='coerce', format='mixed')
    if (not is_official_fia_url(document.document_url) or not document.pdf_sha256
            or pd.isna(published_at) or first_seen.isna().any()
            or published_at > cutoff or first_seen.max() > cutoff):
        return None
    try:
        positions, pit_lane = fia_sprint_positions(published, roster)
    except ValueError:
        return None
    if set(pit_lane) != set(grid.loc[grid.fia_pit_lane_start, 'Driver']):
        return None
    penalties = fia_context.get('sprint_penalties', pd.DataFrame())
    notes = penalties[['driver', 'penalty_type', 'decision_text']].to_dict('records') if not penalties.empty else []
    return {'source': FIA_SPRINT_GRID_SOURCE, 'positions': positions, 'published_positions': published,
            'pit_lane_starts': pit_lane, 'penalties': notes, 'fantasy_lock_utc': lock.isoformat(),
            'document': {'title': document.document_title, 'url': document.document_url,
                         'pdf_sha256': document.pdf_sha256, 'published_at_utc': published_at.isoformat(),
                         'first_seen_at_utc': first_seen.max().isoformat()}}


def valid_fia_sprint_evidence(grid, roster, cutoff, lock):
    from src.data_sources.fia_documents import is_official_fia_url
    from src.fantasy_market import instant

    document = grid.get('document', {})
    published = instant(document.get('published_at_utc'))
    seen = instant(document.get('first_seen_at_utc'))
    try:
        positions, pit_lane = fia_sprint_positions(grid.get('published_positions'), roster)
    except ValueError:
        return False
    return bool(grid.get('source') == FIA_SPRINT_GRID_SOURCE and cutoff and lock and cutoff < lock
                and instant(grid.get('fantasy_lock_utc')) == lock and published and seen
                and max(published, seen) <= cutoff and is_official_fia_url(document.get('url', ''))
                and document.get('pdf_sha256') and grid.get('positions') == positions
                and grid.get('pit_lane_starts') == pit_lane)


def load_sprint_qualifying_session(year, event):
    import fastf1

    session = fastf1.get_session(year, event, 'SQ')
    # FastF1 needs race control for deleted laps and telemetry for its UTC clock.
    session.load(laps=True, telemetry=True, weather=False, messages=True)
    return session


def sprint_qualifying_grid(session, roster, cutoff) -> tuple[dict[str, int], str]:
    """Use complete SQ classification observed before the feature cutoff."""
    from src.app_services.beta import completed_session_data

    try:
        if completed_session_data(session) is not True:
            raise ValueError('Sprint Qualifying is still unconfirmed.')
        status = session.session_status.dropna(subset=['Status'])
        end_time = pd.to_timedelta(status.Time.iloc[-1], errors='coerce')
        completed = pd.to_datetime(session.t0_date, utc=True, errors='coerce') + end_time
        asof = pd.Timestamp(cutoff)
        if asof.tzinfo is None or pd.isna(completed) or completed > asof:
            raise ValueError('Sprint Qualifying completion is unavailable at the forecast cutoff.')
        results = session.results
        drivers = results.Abbreviation.fillna('').astype(str).str.strip().str.upper()
        ranks = pd.to_numeric(results.Position, errors='coerce')
    except (AttributeError, KeyError, TypeError, DataNotLoadedError) as exc:
        raise ValueError('Sprint Qualifying timing or classification is unavailable.') from exc
    if (drivers.eq('').any() or drivers.duplicated().any() or ranks.isna().any()
            or not ranks.between(1, len(drivers)).all() or not ranks.eq(ranks.round()).all()):
        raise ValueError('Sprint Qualifying classification is incomplete or ambiguous.')
    positions = dict(zip(drivers, ranks.astype(int)))
    if not complete_sprint_grid(positions, roster):
        raise ValueError('Sprint Qualifying classification does not match the complete FP1 roster.')
    return positions, completed.isoformat()


def sprint_laps(race_laps: float, *, lap_length_metres: int | None = None) -> int:
    """Use the first full lap beyond 100 km when the layout length is known."""
    if lap_length_metres is not None:
        return 100_000 // lap_length_metres + 1
    return max(1, math.ceil(float(race_laps) * 100.0 / 305.0))


def simulate_sprints(features: pd.DataFrame, n_sims: int, seed: int, *,
                     overtaking_difficulty: float = 0.55,
                     weather_modifiers: dict | None = None,
                     grid_loss_multiplier: float | None = None,
                     lap_length_metres: int | None = None,
                     sprint_grid: dict[str, int] | None = None,
                     fia_grid: dict[str, int] | None = None) -> pd.DataFrame:
    """Return one row per sim and driver with sprint result columns."""
    from src.simulate import _prepare_features, _sim_param, _weather_value

    base = _prepare_features(features)
    n_drivers = len(base)
    race_laps = float(base['estimated_race_laps'].median())
    laps = sprint_laps(race_laps, lap_length_metres=lap_length_metres)
    share = laps / race_laps

    uncertainty_factor = _weather_value(weather_modifiers, 'uncertainty_factor', 1.0)
    chaos_factor = _weather_value(weather_modifiers, 'chaos_factor', 1.0)
    dnf_factor = _weather_value(weather_modifiers, 'dnf_factor', 1.0)
    if grid_loss_multiplier is None:
        grid_loss_multiplier = _sim_param('grid_loss_multiplier', 1.65)

    pace = base['race_pace_score'].to_numpy(dtype=float)
    grid = base['grid_position'].to_numpy(dtype=float)
    confidence = base['grid_confidence'].to_numpy(dtype=float)
    if sprint_grid is not None:
        if not complete_sprint_grid(sprint_grid, base.Driver):
            raise ValueError('The Sprint grid must cover the complete forecast roster.')
        grid = base.Driver.map(sprint_grid).to_numpy(dtype=float)
        confidence = 1.0
    grid_for_time = grid
    if fia_grid is not None:
        positions, pit_lane = fia_sprint_positions(fia_grid, base.Driver)
        grid = base.Driver.map(positions).to_numpy(dtype=float)
        # As for the GP model, approximate pit-lane starts beyond the full grid
        # while scoring Fantasy position changes relative to the last grid car.
        grid_for_time = grid + base.Driver.isin(pit_lane).to_numpy() * max(1, n_drivers - max(fia_grid.values()))
        confidence = 1.0
    uncertainty = base['performance_uncertainty'].to_numpy(dtype=float)
    dnf_prob = base['reliability_score'].to_numpy(dtype=float)

    deterministic = (pace * laps * _sim_param('race_pace_seconds_multiplier', 0.20)
                     + (grid_for_time - 1) * float(overtaking_difficulty) * confidence * grid_loss_multiplier)

    rng = np.random.default_rng(np.random.SeedSequence([seed, _STREAM]))
    shape = (n_sims, n_drivers)
    noise_scale = uncertainty * _sim_param('race_noise_multiplier', 3.80) * uncertainty_factor * math.sqrt(share)
    times = (deterministic.reshape(1, n_drivers)
             + rng.normal(0.0, 1.0, size=shape) * noise_scale
             + rng.normal(0.0, _sim_param('start_noise_seconds', 1.15), size=shape)
             + rng.normal(0.0, _sim_param('chaos_noise_seconds', 1.25) * chaos_factor * math.sqrt(share), size=shape))

    dnf = rng.random(shape) < np.clip(dnf_prob * dnf_factor * share, 0.001, 0.20).reshape(1, n_drivers)
    # Retirements finish behind every classified car, in a random order.
    times = np.where(dnf, 1e6 + rng.random(shape), times)

    order = np.argsort(times, axis=1)
    positions = np.empty_like(order)
    positions[np.arange(n_sims)[:, None], order] = np.arange(1, n_drivers + 1)

    points = np.zeros(shape)
    for position, value in SPRINT_POINTS.items():
        points[positions == position] = value
    points = np.where(dnf, 0.0, points)

    # One award per Sprint with at least one eligible finisher. Draw after
    # the race so awarding the bonus cannot perturb the finishing order.
    lap_times = np.where(dnf, np.inf, pace + rng.normal(0.0, 1.0, size=shape))
    fastest = np.zeros(shape, dtype=bool)
    fastest[np.arange(n_sims), lap_times.argmin(axis=1)] = np.isfinite(lap_times.min(axis=1))

    return pd.DataFrame({
        'sprint_fastest_lap': fastest.reshape(-1),
        'sim_id': np.repeat(np.arange(n_sims), n_drivers),
        'Driver': np.tile(base['Driver'].to_numpy(), n_sims),
        'sprint_grid_position': np.tile(grid.astype(int), n_sims),
        'sprint_position': positions.reshape(-1),
        'sprint_points': points.reshape(-1),
        'sprint_dnf': dnf.reshape(-1),
        'sprint_positions_gained': (grid.reshape(1, n_drivers) - positions).reshape(-1),
        'sprint_laps': laps,
        'sprint_model': VERSION,
    })


def add_sprints(results: pd.DataFrame, sprints: pd.DataFrame) -> pd.DataFrame:
    """Join sprint columns to raw race results on sim and driver."""
    return results.merge(sprints, on=['sim_id', 'Driver'], how='left', validate='one_to_one')


def is_sprint_weekend(year: int, event, laps_say_sprint: bool = False) -> bool:
    """Sprint format from the FastF1 schedule; SQ/S laps also count."""
    if laps_say_sprint:
        return True
    try:
        import fastf1
        event_format = str(fastf1.get_event(int(year), event).get('EventFormat', ''))
    except Exception:
        return False
    return event_format.lower().startswith('sprint')
