from __future__ import annotations

from typing import Any
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.model_config import (
    DEFAULT_BASE_LAP_TIME,
    DEFAULT_PIT_AND_RACE_ALLOWANCE,
    DEFAULT_RACE_LAPS,
    MODEL_VERSION,
    RACE_LAPS_BY_EVENT_KEYWORD,
    SESSION_WEIGHTS,
    Q_RACE_TIME_MODEL,
)


def configured_race_time_model(root: Path, session: str) -> str:
    """The workspace's explicit Q setting; old configs retain legacy behaviour."""
    if str(session).upper() != 'Q':
        return 'legacy'
    path = Path(root) / 'config/default_run_config.json'
    if not path.is_file():
        return 'legacy'
    profile = json.loads(path.read_text(encoding='utf-8')).get('model', {}).get('q_race_time_model', 'legacy')
    if profile not in {'legacy', Q_RACE_TIME_MODEL}:
        raise ValueError('Unknown q_race_time_model.')
    return profile


def saved_race_time_model(folder: Path) -> str:
    path = Path(folder) / 'frozen/features.csv'
    frame = pd.read_csv(path) if path.is_file() else pd.DataFrame()
    if 'race_time_model' not in frame or frame.empty:
        return 'legacy'
    profiles = frame.race_time_model.fillna('legacy').unique()
    if len(profiles) != 1 or profiles[0] not in {'legacy', Q_RACE_TIME_MODEL}:
        raise ValueError('Saved race-time model is ambiguous or unsupported.')
    return str(profiles[0])


def _to_numeric_series(
    df: pd.DataFrame,
    column: str,
    default: float = np.nan,
) -> pd.Series:
    if column not in df.columns:
        return pd.Series([default] * len(df), index=df.index, dtype="float64")

    return pd.to_numeric(df[column], errors="coerce").fillna(default)


def _normalise_lower_is_better(series: pd.Series) -> pd.Series:
    values = pd.to_numeric(series, errors="coerce")

    if values.notna().sum() == 0:
        return pd.Series([0.0] * len(values), index=values.index)

    values = values.fillna(values.median())
    values = values - values.min()

    return values.clip(lower=0.0)


def _estimate_race_laps(metadata: dict | None) -> int:
    if not metadata:
        return DEFAULT_RACE_LAPS

    if metadata.get('year') is not None:
        from src.venues import venue_for_context
        venue = venue_for_context(metadata)
        return int(venue['race_laps']) if venue.get('race_laps') else DEFAULT_RACE_LAPS

    event_name = str(metadata.get("event", "")).lower()

    for keyword, laps in RACE_LAPS_BY_EVENT_KEYWORD.items():
        if keyword in event_name:
            return laps

    return DEFAULT_RACE_LAPS


def _estimate_base_lap_time(features: pd.DataFrame) -> float:
    candidates: list[float] = []

    for col in ["race_pace", "projected_lap_time", "best_lap", "true_pace"]:
        if col not in features.columns:
            continue

        values = pd.to_numeric(features[col], errors="coerce").dropna()
        values = values[(values >= 45) & (values <= 160)]

        if not values.empty:
            candidates.append(float(values.quantile(0.20)))

    if candidates:
        return float(np.median(candidates))

    return DEFAULT_BASE_LAP_TIME


def _session_weight(
    session_type: str | None,
    key: str,
    default: float,
) -> float:
    session = str(session_type or "").upper()

    if session not in SESSION_WEIGHTS:
        return default

    return float(SESSION_WEIGHTS[session].get(key, default))


def add_performance_profile(
    model_features: pd.DataFrame,
    current_features: pd.DataFrame | None = None,
    baseline_features: pd.DataFrame | None = None,
    current_session_type: str | None = None,
    metadata: dict | None = None,
    pace_blend: str = 'legacy',
    q_race_time_model: str = 'legacy',
) -> pd.DataFrame:
    """
    Adds the central performance profile used by the simulation engine.

    Lower score is better for pace-style columns.

    This does not remove any existing columns, so old reports should keep working.
    """

    if pace_blend not in {'legacy', 'single_pace_blend_v1'}:
        raise ValueError('Unknown pace blend.')
    if q_race_time_model not in {'legacy', Q_RACE_TIME_MODEL}:
        raise ValueError('Unknown q_race_time_model.')
    if model_features.empty:
        return model_features.copy()

    output = model_features.copy()

    race_laps = _estimate_race_laps(metadata)
    base_lap_time = _estimate_base_lap_time(output)

    model_pace = _normalise_lower_is_better(
        _to_numeric_series(output, "model_pace", 0.0)
    )

    relative_pace = _normalise_lower_is_better(
        _to_numeric_series(output, "relative_pace", 0.0)
    )

    current_pace = _normalise_lower_is_better(
        _to_numeric_series(output, "current_relative_pace_capped", np.nan)
    )

    if current_pace.isna().all():
        current_pace = _normalise_lower_is_better(
            _to_numeric_series(output, "current_relative_pace", np.nan)
        )

    baseline_pace = _normalise_lower_is_better(
        _to_numeric_series(output, "baseline_relative_pace", np.nan)
    )

    baseline_pace = baseline_pace.fillna(model_pace)

    current_signal_quality = _to_numeric_series(
        output,
        "current_signal_quality",
        0.50,
    ).clip(0.0, 1.0)

    quali_weight_base = _session_weight(
        current_session_type,
        "quali",
        0.25,
    )

    race_weight_base = _session_weight(
        current_session_type,
        "race",
        0.25,
    )

    strategy_weight_base = _session_weight(
        current_session_type,
        "strategy",
        0.15,
    )

    quali_weight = (
        quali_weight_base * current_signal_quality
    ).clip(0.0, 0.85)

    race_weight = (
        race_weight_base * current_signal_quality
    ).clip(0.0, 0.80)

    strategy_weight = (
        strategy_weight_base * current_signal_quality
    ).clip(0.0, 0.65)

    output["quali_pace_score"] = (
        quali_weight * current_pace.fillna(model_pace)
        + (1 - quali_weight) * model_pace
    )

    output["quali_pace_score"] = _normalise_lower_is_better(
        output["quali_pace_score"]
    )

    output["race_pace_score"] = (
        race_weight * relative_pace.fillna(model_pace)
        + (1 - race_weight) * baseline_pace.fillna(model_pace)
    )

    output["race_pace_score"] = _normalise_lower_is_better(
        output["race_pace_score"]
    )

    matched_stints = current_features is not None and 'long_run_confidence' in current_features
    if matched_stints:
        practice = current_features.set_index('Driver')
        confidence = output['Driver'].map(practice['long_run_confidence']).fillna(0.0)
        observed = pd.to_numeric(output['Driver'].map(practice['long_run_relative_pace']), errors='coerce')
        # A qualifying lap remains a qualifying signal; race pace receives a
        # separate sustained-run estimate. With no matched runs, use history.
        weight = (_session_weight('FP2', 'race', 0.24) * confidence).clip(0.0, 0.24)
        output['race_pace_score'] = _normalise_lower_is_better(
            weight * observed.fillna(baseline_pace) + (1 - weight) * baseline_pace
        )
        output['long_run_laps'] = output['Driver'].map(practice['long_run_laps']).fillna(0).astype(int)
        output['long_run_confidence'] = confidence
        output['matched_long_run_weight'] = weight

    deg_per_lap = _to_numeric_series(output, "deg_per_lap", 0.0)
    lap_std = _to_numeric_series(output, "lap_std", 1.5)
    uncertainty = _to_numeric_series(output, "model_uncertainty", 1.2)
    if matched_stints:
        # Sparse/unknown-fuel runs should widen uncertainty, not DNF risk.
        uncertainty = (uncertainty + (1 - confidence) * 0.20).clip(0.7, 4.0)

    output["tyre_deg_score"] = deg_per_lap.clip(-0.04, 0.18)

    output["long_run_pace_score"] = (
        output["race_pace_score"]
        + output["tyre_deg_score"].clip(lower=0.0) * 12.0
        + lap_std.clip(0.0, 8.0) * 0.04
    )

    output["long_run_pace_score"] = _normalise_lower_is_better(
        output["long_run_pace_score"]
    )

    dnf_prob = _to_numeric_series(output, "dnf_prob", 0.045)
    output["reliability_score"] = dnf_prob.clip(0.005, 0.30)

    grid_position = _to_numeric_series(output, "grid_position", np.nan)

    if grid_position.notna().any():
        grid_position = grid_position.fillna(grid_position.median())
        output["start_score"] = ((grid_position - 1) / 19.0).clip(0.0, 1.0)
    else:
        output["start_score"] = 0.50

    output["strategy_score"] = (
        strategy_weight * (
            output["tyre_deg_score"].clip(lower=0.0) * 4.0
            + uncertainty.clip(0.8, 3.0) * 0.10
        )
        + (1 - strategy_weight) * (
            output["tyre_deg_score"].clip(lower=0.0) * 2.0
            + 0.15
        )
    ).clip(0.0, 1.50)

    output["performance_uncertainty"] = (
        uncertainty
        + lap_std.clip(0.0, 8.0) * 0.06
        + (1 - current_signal_quality) * 0.30
    ).clip(0.70, 4.00)

    output["quali_weight_used"] = quali_weight
    output["race_weight_used"] = race_weight
    output["strategy_weight_used"] = strategy_weight

    output["estimated_race_laps"] = race_laps
    if metadata and metadata.get('year') is not None:
        from src.venues import venue_for_context
        venue = venue_for_context(metadata)
        output['circuit_id'] = venue.get('circuit_id')
        output['circuit_layout_id'] = venue.get('layout_id')
        output['race_laps_source'] = venue['race_laps_source'] if venue.get('race_laps') else 'generic_assumption_venue_unresolved'
    output["projected_lap_time"] = base_lap_time + output["race_pace_score"]

    output["base_winner_race_time_seconds"] = (
        base_lap_time * race_laps + DEFAULT_PIT_AND_RACE_ALLOWANCE
    )

    output["performance_model_version"] = MODEL_VERSION
    if matched_stints:
        output['performance_model_version'] = 'matched_stints_v2'

    if pace_blend == 'single_pace_blend_v1':
        if matched_stints:
            raise ValueError('Test matched-stint and single-pass pace separately.')
        from src.accuracy_candidates import single_pace_blend
        output = single_pace_blend(output, str(current_session_type or 'PRE'))

    output['race_time_model'] = q_race_time_model if str(current_session_type).upper() == 'Q' else 'legacy'
    return output
