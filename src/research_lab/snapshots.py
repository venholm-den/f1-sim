"""Read and validate the existing frozen Q input format."""

from datetime import datetime
import json
from pathlib import Path
import platform

import numpy as np
import pandas as pd

from src import model_config, simulate
from src.app_services.beta import verified_snapshot
from src.app_services.prediction_trials import simulation_inputs
from src.stage_ensemble_benchmark import digest

from .schemas import FileHash, RaceSnapshot

ROOT = Path(__file__).resolve().parents[2]
REQUIRED = {'driver_roster.csv', 'features.csv', 'forecast_config.json', 'simulation_inputs.json'}
# The initial scenario supports the aggregate engine with a fixed grid.
SUPPORTED_INPUTS = {'overtaking_difficulty', 'weather_modifiers', 'parameter_overrides', 'grid_loss_multiplier'}


def inspect_snapshot(forecast: Path) -> RaceSnapshot:
    frozen = forecast / 'frozen'
    manifest_path = frozen / 'manifest.json'
    manifest_sha = digest(manifest_path)
    manifest = verified_snapshot(forecast)
    context = manifest['context']
    if manifest['schema_version'] != 1 or manifest['category'] != 'prospective' or context['session'] != 'Q':
        raise ValueError('Select a prospective frozen qualifying forecast.')
    if not REQUIRED.issubset(manifest['files']):
        raise ValueError('The frozen qualifying forecast requires recorded simulator inputs and roster.')
    for module in (simulate, model_config):
        path = Path(module.__file__)
        if digest(path) != manifest['model_source_hashes'].get(path.name):
            raise ValueError(f'Frozen simulator source differs for {path.name}.')
    runtime = manifest['runtime_provenance']
    if runtime['python'] != platform.python_version() or any(
        package.__version__ != runtime['packages'].get(package.__name__) for package in (np, pd)
    ):
        raise ValueError('Frozen Python, NumPy or pandas version differs.')

    inputs = json.loads((frozen / 'simulation_inputs.json').read_text(encoding='utf-8'))
    if not isinstance(inputs, dict) or set(inputs) - SUPPORTED_INPUTS:
        raise ValueError('This scenario supports aggregate-engine snapshots with a fixed grid.')
    config = json.loads((frozen / 'forecast_config.json').read_text(encoding='utf-8'))['run']
    identity = ('year', 'event', 'session')
    cutoff = datetime.fromisoformat(context['data_cutoff_utc'])
    if any(config[key] != context[key] for key in identity) or (
        datetime.fromisoformat(config['feature_cutoff_utc']) != cutoff
    ):
        raise ValueError('Frozen run configuration differs from the manifest event or cutoff.')
    roster = pd.read_csv(frozen / 'driver_roster.csv', usecols=['Driver', 'Team'])
    features = pd.read_csv(frozen / 'features.csv', usecols=['Driver', 'Team'])
    for frame in (roster, features):
        if frame.isna().any().any() or frame.Driver.duplicated().any():
            raise ValueError('Frozen inputs contain missing or duplicate driver entries.')
    if not roster.sort_values('Driver', ignore_index=True).equals(
        features.sort_values('Driver', ignore_index=True)
    ):
        raise ValueError('Frozen features and roster differ.')

    if digest(manifest_path) != manifest_sha:
        raise ValueError('The snapshot manifest changed during verification.')
    return RaceSnapshot(
        snapshot_id=manifest_sha, year=context['year'], round=context['round'], event=context['event'],
        cutoff_utc=cutoff,
        captured_at_utc=datetime.fromisoformat(manifest['created_at_utc']),
        race_start_utc=datetime.fromisoformat(context['race_start_utc']),
        roster=tuple(sorted(roster.Driver)),
        artifacts=tuple(FileHash(name=name, sha256=sha) for name, sha in sorted(manifest['files'].items())),
        original_seed=config['random_seed'], original_simulations=config['n_sims'],
    )


def load_simulation_inputs(forecast: Path, snapshot: RaceSnapshot):
    # Reuse the existing parity gate at the archived simulation count and seed.
    features, inputs, _ = simulation_inputs(ROOT, forecast, verified_snapshot(forecast))
    if inspect_snapshot(forecast) != snapshot:
        raise ValueError('Frozen forecast changed during baseline reproduction.')
    return features, inputs
