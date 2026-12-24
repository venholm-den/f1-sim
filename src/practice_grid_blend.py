"""Pre-lock qualifying order from every practice session plus recent qualifying.

The established pre-lock grid ranks drivers by the latest practice session's
long-run style pace (``relative_pace``). Qualifying is a one-lap contest, so
this candidate ranks each driver by a weighted average of one-lap gaps:

* best clean lap in each completed practice session (FP1, FP2, FP3), as a
  percentage gap to that session's fastest lap, capped so that a driver who
  never ran a low-fuel lap is not pushed off the end of the scale;
* Sprint Qualifying, when the Fantasy lock falls after it;
* the driver's percentage gap to pole in up to five earlier qualifying
  sessions, decaying with age, partly pooled with the team's best car.

Only sessions that finished before the lock can be passed in. Weights were
chosen on 2022-2024 and checked on 2025-2026 (docs/prelock-accuracy.md).
With this grid the race simulation leans harder on starting position
(grid_loss_multiplier 9 instead of 1.65) and samples the grid around the
estimate; a stronger grid weight with the established grid made it worse.
"""
from __future__ import annotations

from typing import Iterable, Mapping

import numpy as np
import pandas as pd

DEFAULT_WEIGHTS = {
    'FP1': 0.5,
    'FP2': 1.0,
    'FP3': 3.0,
    'SQ': 3.0,
    'prior': 3.0,
}
PRIOR_DECAY = 0.8
PRIOR_RACES = 5
TEAM_POOL = 0.3
GAP_CAP_PERCENT = 5.0
MIN_DRIVERS = 10
# Grid-to-race weight used with a blended pre-qualifying grid (live default 1.65).
PRELOCK_GRID_LOSS_MULTIPLIER = 9.0
PRACTICE_SESSIONS = ('FP1', 'FP2', 'FP3', 'SQ')


def one_lap_gaps(laps: pd.DataFrame | None, cap: float = GAP_CAP_PERCENT) -> pd.Series:
    """Percentage gap of each driver's best valid lap to the session's best."""
    if laps is None or laps.empty or 'LapTimeSeconds' not in laps:
        return pd.Series(dtype=float)
    valid = laps[pd.to_numeric(laps.LapTimeSeconds, errors='coerce').notna()].copy()
    valid['LapTimeSeconds'] = pd.to_numeric(valid.LapTimeSeconds, errors='coerce')
    for flag in ('Deleted', 'PitOut', 'PitIn'):
        if flag in valid:
            valid = valid[valid[flag].astype(str).str.lower() != 'true']
    best = valid.groupby('Driver').LapTimeSeconds.min()
    best = best[best > 0]
    if len(best) < MIN_DRIVERS:
        return pd.Series(dtype=float)
    return ((best / best.min() - 1.0) * 100.0).clip(upper=cap)


def _prior_gap(drivers: pd.Index, teams: pd.Series, prior: list[tuple[pd.Series, pd.Series]]) -> pd.Series:
    """Decayed mean of earlier qualifying gaps, pooled towards the team's best car."""
    driver_sum = pd.Series(0.0, index=drivers)
    driver_weight = pd.Series(0.0, index=drivers)
    team_sum = pd.Series(0.0, index=drivers)
    team_weight = pd.Series(0.0, index=drivers)
    for age, (gaps, prior_teams) in enumerate(reversed(prior[-PRIOR_RACES:])):
        weight = PRIOR_DECAY ** age
        own = gaps.reindex(drivers)
        driver_sum += own.fillna(0.0) * weight
        driver_weight += own.notna() * weight
        best_by_team = gaps.groupby(prior_teams.reindex(gaps.index)).min()
        car = teams.reindex(drivers).map(best_by_team)
        team_sum += car.fillna(0.0) * weight
        team_weight += car.notna() * weight
    own = driver_sum / driver_weight.replace(0.0, np.nan)
    car = team_sum / team_weight.replace(0.0, np.nan)
    pooled = (1 - TEAM_POOL) * own + TEAM_POOL * car
    return pooled.fillna(own).fillna(car)


def qualifying_score(
    drivers: Iterable[str],
    teams: Mapping[str, str],
    practice: Mapping[str, pd.DataFrame | None],
    prior: list[tuple[pd.Series, pd.Series]],
    weights: Mapping[str, float] | None = None,
) -> pd.Series:
    """Lower is faster. ``prior`` holds (gap to pole, team) per earlier qualifying, oldest first."""
    weights = {**DEFAULT_WEIGHTS, **(weights or {})}
    index = pd.Index([str(d) for d in drivers])
    team_series = pd.Series(teams).reindex(index)
    parts = []
    for name, laps in practice.items():
        if name not in weights or weights[name] <= 0:
            continue
        gaps = one_lap_gaps(laps)
        if not gaps.empty:
            parts.append((weights[name], gaps.reindex(index)))
    if prior and weights['prior'] > 0:
        parts.append((weights['prior'], _prior_gap(index, team_series, prior)))
    if not parts:
        return pd.Series(np.nan, index=index)
    total = sum(w * s.fillna(0.0) for w, s in parts)
    weight = sum(w * s.notna() for w, s in parts)
    return total / weight.replace(0, np.nan)


def apply_blended_grid(frame: pd.DataFrame, score: pd.Series) -> pd.DataFrame:
    """Re-rank an estimated grid by ``score``; drivers without evidence keep their relative order at the back."""
    if not frame.grid_source.eq('estimated_model_grid').all():
        raise ValueError('A blended grid replaces only an estimated pre-qualifying grid.')
    values = frame.Driver.astype(str).map(score)
    fallback = frame.grid_position.rank(method='first')
    order = pd.DataFrame({'missing': values.isna(), 'score': values.fillna(np.inf), 'fallback': fallback},
                         index=frame.index).sort_values(['missing', 'score', 'fallback'], kind='stable').index
    grid = pd.Series(range(1, len(order) + 1), index=order)
    return frame.assign(grid_position=grid, estimated_grid_position=grid)


def prior_from_sessions(sessions) -> list[tuple[pd.Series, pd.Series]]:
    """(gap to pole, team) for each loaded qualifying session, oldest first."""
    prior = []
    for session in reversed(list(sessions)):
        laps = getattr(session, 'laps', None)
        if laps is None or len(laps) == 0:
            continue
        laps = pd.DataFrame(laps)
        if 'LapTimeSeconds' not in laps and 'LapTime' in laps:
            laps = laps.assign(LapTimeSeconds=pd.to_timedelta(laps.LapTime).dt.total_seconds())
        if 'PitOutTime' in laps and 'PitOut' not in laps:
            laps = laps.assign(PitOut=laps.PitOutTime.notna(), PitIn=laps.PitInTime.notna())
        gaps = one_lap_gaps(laps)
        if gaps.empty:
            continue
        teams = laps.dropna(subset=['Driver']).groupby('Driver').Team.last()
        prior.append((gaps, teams))
    return prior


SESSION_ORDER = {'FP1': 1, 'SQ': 2, 'FP2': 2, 'FP3': 3}


def practice_from_lap_details(all_laps: pd.DataFrame | None, forecast_session: str | None = None,
                              *, include_sq: bool = False) -> dict[str, pd.DataFrame]:
    """Split the exported weekend lap details into the sessions this candidate reads.

    Only sessions up to ``forecast_session`` are kept, so re-running a past
    weekend cannot use later practice. Sprint Qualifying needs ``include_sq``
    (a lock after it) as well.
    """
    if all_laps is None or all_laps.empty or 'Session' not in all_laps:
        return {}
    limit = SESSION_ORDER.get(str(forecast_session).upper(), 3) if forecast_session else 3
    return {name: group for name, group in all_laps.groupby('Session')
            if name in PRACTICE_SESSIONS and (include_sq if name == 'SQ' else SESSION_ORDER[name] <= limit)}


def apply_prelock_grid(features: pd.DataFrame, practice: Mapping[str, pd.DataFrame],
                       prior: list[tuple[pd.Series, pd.Series]]) -> tuple[pd.DataFrame, dict]:
    """practice_blend_v1: re-rank an estimated grid; returns features and provenance."""
    if features.empty or not features.grid_source.eq('estimated_model_grid').all():
        return features, {'prelock_grid_model': 'practice_blend_v1', 'applied': False,
                          'reason': 'grid is not an estimated pre-qualifying grid'}
    teams = dict(zip(features.Driver.astype(str), features.Team.astype(str)))
    score = qualifying_score(features.Driver, teams, practice, prior)
    if score.isna().all():
        return features, {'prelock_grid_model': 'practice_blend_v1', 'applied': False,
                          'reason': 'no practice or qualifying evidence'}
    blended = apply_blended_grid(features, score)
    return blended, {'prelock_grid_model': 'practice_blend_v1', 'applied': True,
                     'sessions': sorted(practice), 'prior_qualifying': len(prior),
                     'grid_loss_multiplier': PRELOCK_GRID_LOSS_MULTIPLIER, 'sample_estimated_grid': True,
                     'grid': dict(zip(blended.Driver.astype(str), blended.grid_position.astype(int)))}
