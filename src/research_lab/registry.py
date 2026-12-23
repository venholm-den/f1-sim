"""Single-coordinator DuckDB registry and transactional experiment results."""

from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory

import duckdb
import numpy as np
import pandas as pd
import pydantic

from src.stage_ensemble_benchmark import digest

from .schemas import ExperimentProposal, ExperimentResult, RaceSnapshot, content_id
from .snapshots import ROOT, inspect_snapshot

SCHEMA_VERSION = 2
MIGRATIONS = (Path(__file__).with_suffix('.sql'), Path(__file__).with_name('registry_v2.sql'))


@contextmanager
def transaction(db):
    db.begin()
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def initialize(db):
    with transaction(db):
        db.execute('CREATE TABLE IF NOT EXISTS registry_version (version INTEGER PRIMARY KEY)')
        versions = db.execute('SELECT version FROM registry_version').fetchall()
        current = versions[0][0] if len(versions) == 1 else 0
        if len(versions) > 1 or not 0 <= current <= SCHEMA_VERSION:
            raise ValueError(f'Unsupported research registry version: {versions}.')
        if current < SCHEMA_VERSION:
            for migration in MIGRATIONS[current:]:
                db.execute(migration.read_text(encoding='utf-8'))
            db.execute('DELETE FROM registry_version')
            db.execute('INSERT INTO registry_version VALUES (?)', [SCHEMA_VERSION])


def execution_provenance():
    source_paths = [
        'src/model_config.py', 'src/simulate.py', 'src/app_services/beta.py',
        'src/app_services/prediction_trials.py', 'src/stage_ensemble.py',
        'src/research_lab/runner.py', 'src/research_lab/schemas.py', 'src/research_lab/snapshots.py',
    ]
    return {
        'python': platform.python_version(),
        'platform': platform.platform(),
        'numpy': np.__version__,
        'pandas': pd.__version__,
        'pydantic': pydantic.__version__,
        'duckdb': duckdb.__version__,
        'sources': {name: digest(ROOT / name) for name in source_paths},
    }


def run_worker(forecast: Path, proposal: ExperimentProposal) -> ExperimentResult:
    completed = subprocess.run(
        [sys.executable, '-B', '-m', 'src.research_lab.runner', str(forecast)],
        cwd=ROOT, input=proposal.model_dump_json().encode('utf-8'), capture_output=True,
        timeout=proposal.budget.max_runtime_seconds,
    )
    if completed.returncode:
        diagnostics = completed.stderr.decode('utf-8', errors='replace').strip().splitlines()
        message = diagnostics[-1] if diagnostics else f'worker exit code {completed.returncode}'
        raise ValueError(f'Scenario worker failed. {message}')
    return ExperimentResult.model_validate_json(completed.stdout)


def validate_result(result: ExperimentResult, snapshot: RaceSnapshot, proposal: ExperimentProposal):
    expected_runs = [(arm, seed) for seed in proposal.seeds for arm in ('baseline', 'variant')]
    if result.snapshot_id != snapshot.snapshot_id or [(run.arm, run.seed) for run in result.runs] != expected_runs:
        raise ValueError('Worker returned a different snapshot or run plan.')
    for run in result.runs:
        if run.n_sims != proposal.budget.simulations_per_arm_seed:
            raise ValueError('Worker returned a different simulation count.')
        if tuple(driver.driver for driver in run.drivers) != snapshot.roster:
            raise ValueError('Worker returned a different driver roster.')


def record_event(db, experiment_id, status, detail=None):
    db.execute(
        'INSERT INTO experiment_events (experiment_id, status, detail) VALUES (?, ?, ?)',
        [experiment_id, status, detail],
    )


def complete_experiment(db, experiment_id, result):
    with transaction(db):
        db.executemany('INSERT INTO simulation_runs VALUES (?, ?, ?, ?, ?)', [
            (experiment_id, run.arm, run.seed, run.n_sims, run.grid_loss_multiplier)
            for run in result.runs
        ])
        db.executemany('INSERT INTO driver_results VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)', [
            (experiment_id, run.arm, run.seed, driver.driver, driver.expected_finish,
             driver.win_probability, driver.podium_probability, driver.top10_probability,
             list(driver.position_probabilities))
            for run in result.runs for driver in run.drivers
        ])
        db.execute('INSERT INTO completed_results VALUES (?, ?)', [experiment_id, content_id(result)])
        record_event(db, experiment_id, 'completed')


def run_experiment(db, forecast: Path, proposal: ExperimentProposal, *, verify_repeat=False):
    forecast = forecast.resolve()
    snapshot = inspect_snapshot(forecast)
    if snapshot.snapshot_id != proposal.snapshot_id:
        raise ValueError('Experiment snapshot ID differs from the frozen manifest.')
    provenance = json.dumps(execution_provenance(), sort_keys=True, separators=(',', ':'))
    experiment_id = sha256(f'{content_id(proposal)}:{provenance}'.encode('utf-8')).hexdigest()
    completed = db.execute(
        'SELECT result_sha256 FROM completed_results WHERE experiment_id = ?', [experiment_id],
    ).fetchone()
    if completed:
        if verify_repeat:
            repeat = run_worker(forecast, proposal)
            validate_result(repeat, snapshot, proposal)
            if content_id(repeat) != completed[0]:
                raise ValueError('Repeat simulation differs from the registered result.')
        return experiment_id, 'repeat_verified' if verify_repeat else 'cached'
    if verify_repeat:
        raise ValueError('Complete this experiment before verifying a repeat.')

    with transaction(db):
        db.execute(
            'INSERT INTO snapshots VALUES (?, ?, ?) ON CONFLICT DO NOTHING',
            [snapshot.snapshot_id, str(forecast), snapshot.model_dump_json()],
        )
        inserted = db.execute(
            'INSERT INTO experiments (experiment_id, snapshot_id, spec, execution_provenance) '
            'VALUES (?, ?, ?, ?) ON CONFLICT DO NOTHING RETURNING experiment_id',
            [experiment_id, snapshot.snapshot_id, proposal.model_dump_json(), provenance],
        ).fetchone()
        if inserted:
            record_event(db, experiment_id, 'registered')
        previous = db.execute(
            'SELECT status FROM experiment_events WHERE experiment_id = ? ORDER BY event_id DESC LIMIT 1',
            [experiment_id],
        ).fetchone()
        if previous == ('running',):
            record_event(db, experiment_id, 'failed', 'Previous coordinator exited before completion.')
        record_event(db, experiment_id, 'running')

    try:
        result = run_worker(forecast, proposal)
        validate_result(result, snapshot, proposal)
        if execution_provenance() != json.loads(provenance):
            raise ValueError('Research execution provenance changed during the experiment.')
        complete_experiment(db, experiment_id, result)
    except (Exception, KeyboardInterrupt) as exc:
        record_event(db, experiment_id, 'failed', f'{type(exc).__name__}: {exc}'[:1000])
        raise
    return experiment_id, 'completed'


def records(db, query, experiment_id):
    rows = db.execute(query, [experiment_id])
    columns = [column[0] for column in rows.description]
    return [dict(zip(columns, row)) for row in rows.fetchall()]


COMPARISON_QUERY = 'SELECT * FROM scenario_comparisons WHERE experiment_id = ? ORDER BY driver'


def describe(db, experiment_id):
    experiment = db.execute(
        'SELECT snapshot.spec, snapshot.archive_path, experiment.spec, experiment.execution_provenance, '
        'completed.result_sha256 '
        'FROM experiments experiment JOIN snapshots snapshot USING (snapshot_id) '
        'LEFT JOIN completed_results completed USING (experiment_id) WHERE experiment_id = ?',
        [experiment_id],
    ).fetchone()
    if experiment is None:
        raise ValueError('Experiment ID is absent from the research registry.')
    snapshot, path, proposal, provenance, result_hash = experiment
    return {
        'experiment_id': experiment_id, 'snapshot': json.loads(snapshot), 'archive_path': path,
        'proposal': json.loads(proposal), 'execution_provenance': json.loads(provenance),
        'result_sha256': result_hash,
        'events': records(db, 'SELECT occurred_at, status, detail FROM experiment_events '
                              'WHERE experiment_id = ? ORDER BY event_id', experiment_id),
        'runs': records(db, 'SELECT arm, seed, n_sims, grid_loss_multiplier FROM simulation_runs '
                            'WHERE experiment_id = ? ORDER BY seed, arm', experiment_id),
        'comparisons': records(db, COMPARISON_QUERY, experiment_id),
    }


def export_comparisons(db, experiment_id, directory: Path):
    if not db.execute('SELECT 1 FROM completed_results WHERE experiment_id = ?', [experiment_id]).fetchone():
        raise ValueError('Only completed scenarios can be exported.')
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f'{experiment_id}.parquet'
    with TemporaryDirectory(dir=directory) as staging:
        temporary = Path(staging) / path.name
        db.sql(COMPARISON_QUERY, params=[experiment_id]).write_parquet(str(temporary))
        temporary.replace(path)
    return {'path': str(path), 'sha256': digest(path)}
