import json
from datetime import datetime, timedelta
from pathlib import Path
import platform
import shutil
import subprocess
from types import SimpleNamespace

import numpy as np
import pandas as pd
from pydantic import ValidationError
import pytest

from src import model_config, simulate
from src.research_lab.runner import run_scenario
from src.research_lab.schemas import Budget, ExperimentProposal, GridLossVariant, content_id
from src.research_lab.snapshots import inspect_snapshot
from src.stage_ensemble_benchmark import digest


@pytest.fixture
def frozen_forecast(tmp_path):
    frozen = tmp_path / 'frozen'
    frozen.mkdir()
    context = {
        'year': 2026, 'round': 1, 'event': 'Test Grand Prix', 'session': 'Q',
        'data_cutoff_utc': '2026-03-07T15:00:00Z', 'race_start_utc': '2026-03-08T15:00:00Z',
    }
    features = pd.DataFrame({
        'Driver': ['ABC', 'DEF', 'GHI'], 'Team': ['Team1', 'Team2', 'Team3'],
        'grid_position': [1, 2, 3], 'race_time_model': [model_config.Q_RACE_TIME_MODEL] * 3,
    })
    inputs = {'overtaking_difficulty': 0.55, 'parameter_overrides': {
        'grid_loss_multiplier': 1.2, 'tyre_deg_multiplier': 0., 'long_run_penalty_multiplier': 0.,
    }}
    features.to_csv(frozen / 'features.csv', index=False)
    features[['Driver', 'Team']].to_csv(frozen / 'driver_roster.csv', index=False)
    (frozen / 'simulation_inputs.json').write_text(json.dumps(inputs), encoding='utf-8')
    (frozen / 'forecast_config.json').write_text(json.dumps({'run': {
        **context, 'feature_cutoff_utc': context['data_cutoff_utc'], 'n_sims': 100, 'random_seed': 42,
    }}), encoding='utf-8')
    summary, _, _ = simulate.simulate_races(features, n_sims=100, seed=42, **inputs)
    summary.to_csv(frozen / 'simulation_summary.csv', index=False)
    manifest = {
        'schema_version': 1, 'category': 'prospective', 'context': context,
        'created_at_utc': '2026-03-07T15:01:00Z',
        'files': {path.name: digest(path) for path in frozen.iterdir()},
        'model_source_hashes': {
            Path(module.__file__).name: digest(module.__file__) for module in (simulate, model_config)
        },
        'runtime_provenance': {
            'python': platform.python_version(), 'packages': {'numpy': np.__version__, 'pandas': pd.__version__},
        },
    }
    (frozen / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    return tmp_path


def test_proposal_is_strict_and_bounded():
    snapshot_id = 'a' * 64
    with pytest.raises(ValidationError, match='unique'):
        ExperimentProposal(snapshot_id=snapshot_id, seeds=(42, 42))
    with pytest.raises(ValidationError, match='exceeds'):
        ExperimentProposal(snapshot_id=snapshot_id, budget=Budget(simulations_per_arm_seed=50_000))
    with pytest.raises(ValidationError):
        GridLossVariant(reduction_fraction=float('nan'))
    with pytest.raises(ValidationError):
        ExperimentProposal(snapshot_id=snapshot_id, classification='prospective')
    assert ExperimentProposal(snapshot_id=snapshot_id, seeds=(2, 1)).seeds == (1, 2)


def test_paired_simulation_matches_engine_and_repeats(frozen_forecast):
    snapshot = inspect_snapshot(frozen_forecast)
    proposal = ExperimentProposal(snapshot_id=snapshot.snapshot_id, seeds=(42,),
                                  budget=Budget(simulations_per_arm_seed=100))
    result = run_scenario(frozen_forecast, proposal)
    baseline, variant = result.runs
    assert (baseline.arm, variant.arm) == ('baseline', 'variant')
    assert (baseline.seed, variant.seed) == (42, 42)
    assert baseline.grid_loss_multiplier == 1.2
    assert variant.grid_loss_multiplier == pytest.approx(1.02)
    summary = pd.read_csv(frozen_forecast / 'frozen' / 'simulation_summary.csv').set_index('Driver')
    assert [driver.expected_finish for driver in baseline.drivers] == pytest.approx(
        [summary.loc[driver, 'avg_finish'] for driver in snapshot.roster]
    )
    assert content_id(run_scenario(frozen_forecast, proposal)) == content_id(result)


@pytest.mark.parametrize('tamper', ('bytes', 'parity', 'source', 'cutoff'))
def test_rejects_inconsistent_frozen_evidence(frozen_forecast, tamper):
    frozen = frozen_forecast / 'frozen'
    path = frozen / 'manifest.json'
    manifest = json.loads(path.read_text(encoding='utf-8'))
    if tamper in {'bytes', 'parity'}:
        summary = frozen / 'simulation_summary.csv'
        frame = pd.read_csv(summary)
        frame.loc[0, 'avg_finish'] = 99.
        frame.to_csv(summary, index=False)
        if tamper == 'parity':
            manifest['files'][summary.name] = digest(summary)
        message = 'do not reproduce' if tamper == 'parity' else 'snapshot changed'
    elif tamper == 'source':
        manifest['model_source_hashes']['simulate.py'] = '0' * 64
        message = 'source differs'
    else:
        manifest['context']['data_cutoff_utc'] = manifest['context']['race_start_utc']
        message = 'manifest event or cutoff'
    path.write_text(json.dumps(manifest), encoding='utf-8')
    with pytest.raises(ValueError, match=message):
        snapshot = inspect_snapshot(frozen_forecast)
        proposal = ExperimentProposal(snapshot_id=snapshot.snapshot_id, seeds=(42,),
                                      budget=Budget(simulations_per_arm_seed=100))
        run_scenario(frozen_forecast, proposal)


def test_registry_recovers_after_timeout_and_deduplicates(frozen_forecast, monkeypatch):
    duckdb = pytest.importorskip('duckdb')
    from src.research_lab import registry

    snapshot = inspect_snapshot(frozen_forecast)
    proposal = ExperimentProposal(snapshot_id=snapshot.snapshot_id, seeds=(42, 123),
                                  budget=Budget(simulations_per_arm_seed=100))

    def timeout(*args):
        raise subprocess.TimeoutExpired('worker', 1)

    record_event = registry.record_event

    def fail_completion(connection, experiment_id, status, detail=None):
        if status == 'completed':
            raise RuntimeError('simulated completion write failure')
        record_event(connection, experiment_id, status, detail)

    with duckdb.connect() as db:
        registry.initialize(db)
        with monkeypatch.context() as patch:
            patch.setattr(registry, 'run_worker', timeout)
            with pytest.raises(subprocess.TimeoutExpired):
                registry.run_experiment(db, frozen_forecast, proposal)
        assert db.execute('SELECT count(*) FROM simulation_runs').fetchone() == (0,)

        with monkeypatch.context() as patch:
            patch.setattr(registry, 'record_event', fail_completion)
            with pytest.raises(RuntimeError, match='completion write failure'):
                registry.run_experiment(db, frozen_forecast, proposal)
        for table in ('simulation_runs', 'driver_results', 'completed_results'):
            assert db.execute(f'SELECT count(*) FROM {table}').fetchone() == (0,)

        experiment_id, status = registry.run_experiment(db, frozen_forecast, proposal)
        assert status == 'completed'
        assert registry.run_experiment(db, frozen_forecast, proposal) == (experiment_id, 'cached')
        assert registry.run_experiment(db, frozen_forecast, proposal, verify_repeat=True) == (
            experiment_id, 'repeat_verified',
        )
        report = registry.describe(db, experiment_id)
        assert [event['status'] for event in report['events']] == [
            'registered', 'running', 'failed', 'running', 'failed', 'running', 'completed',
        ]
        assert len(report['runs']) == 4
        assert len(report['comparisons']) == 3
        assert sum(row['expected_finish_delta'] for row in report['comparisons']) == pytest.approx(0.)
        exported = registry.export_comparisons(db, experiment_id, frozen_forecast / 'exports')
        assert exported['sha256'] == digest(exported['path'])
        assert db.read_parquet(exported['path']).count('*').fetchone() == (3,)


def official_packet(directory, snapshot, positions):
    directory.mkdir()
    actual = pd.DataFrame({
        'Driver': snapshot.roster, 'actual_position': positions, 'actual_status': 'Finished',
        'actual_result_source': 'fastf1_results',
    })
    for name in ('actual_results.csv', 'score_comparison.csv'):
        actual.to_csv(directory / name, index=False)
    (directory / 'score.json').write_text(json.dumps({
        'snapshot_sha256': snapshot.snapshot_id, 'category': 'prospective', 'drivers': len(positions),
        'evaluated_at_utc': (snapshot.race_start_utc + timedelta(hours=8)).isoformat(),
    }), encoding='utf-8')
    return directory


def test_prospective_workflow_scores_each_race_once(frozen_forecast, tmp_path, monkeypatch):
    duckdb = pytest.importorskip('duckdb')
    from src.research_lab import cohorts, dashboard, evaluation, registry, reporting

    snapshot = inspect_snapshot(frozen_forecast)
    timing = snapshot.race_start_utc - timedelta(hours=49)
    capture_time = snapshot.captured_at_utc + timedelta(minutes=1)
    scoring_time = snapshot.race_start_utc + timedelta(hours=9)
    monkeypatch.setattr(registry, 'run_worker', run_scenario)
    with duckdb.connect() as db:
        registry.initialize(db)
        late = cohorts.register(db, 'Late', now=snapshot.cutoff_utc, root=tmp_path)
        with pytest.raises(ValueError, match='Preregister before'):
            cohorts.capture(db, late, frozen_forecast, clock=lambda: capture_time)
        cohort_id = cohorts.register(db, 'Grid loss Q', now=timing, root=tmp_path, target_races=6)
        with pytest.raises(ValueError, match='before the race'):
            cohorts.capture(db, cohort_id, frozen_forecast, clock=lambda: scoring_time)
        experiment = cohorts.capture(db, cohort_id, frozen_forecast, clock=lambda: capture_time)
        assert cohorts.capture(db, cohort_id, frozen_forecast, clock=lambda: capture_time) == experiment
        pending = reporting.report(db, experiment)
        assert pending['classification'] == 'prospective'
        assert cohorts.status(db, cohort_id)['comparison']['race_count'] == 0

        partial = official_packet(tmp_path / 'partial', snapshot, [1, 2, 2])
        with pytest.raises(ValueError, match='complete official finishing order'):
            evaluation.evaluate(db, experiment, partial, now=scoring_time)
        score = official_packet(tmp_path / 'score', snapshot, [2, 3, 1])
        seed_scores = evaluation.evaluate(db, experiment, score, now=scoring_time)
        assert evaluation.evaluate(db, experiment, score, now=scoring_time) == seed_scores
        assert len(seed_scores) == 6
        assert all(0 <= row['rps'] <= 1 for row in seed_scores)
        with pytest.raises(ValueError, match='distinct races'):
            evaluation.comparison(db, [experiment, experiment])

        archive = tmp_path / 'outputs' / 'app_runs'
        next_forecast = archive / 'next_forecast'
        shutil.copytree(frozen_forecast / 'frozen', next_forecast / 'frozen')
        manifest_path = next_forecast / 'frozen' / 'manifest.json'
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        manifest['context']['round'] = snapshot.round + 1
        for key in ('data_cutoff_utc', 'race_start_utc'):
            manifest['context'][key] = (datetime.fromisoformat(manifest['context'][key]) + timedelta(days=7)).isoformat()
        manifest['created_at_utc'] = (snapshot.captured_at_utc + timedelta(days=7)).isoformat()
        config_path = next_forecast / 'frozen' / 'forecast_config.json'
        config = json.loads(config_path.read_text(encoding='utf-8'))
        config['run']['feature_cutoff_utc'] = manifest['context']['data_cutoff_utc']
        config_path.write_text(json.dumps(config), encoding='utf-8')
        manifest['files'][config_path.name] = digest(config_path)
        manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
        next_snapshot = inspect_snapshot(next_forecast)
        next_capture = cohorts.poll(db, cohort_id, root=tmp_path, clock=lambda: capture_time + timedelta(days=7))
        assert [row['status'] for row in next_capture['outcomes']] == ['captured']
        sibling = archive / 'later_grid_revision'
        shutil.copytree(next_forecast / 'frozen', sibling / 'frozen')
        sibling_path = sibling / 'frozen' / 'manifest.json'
        manifest['revision_reason'] = 'grid revision'
        sibling_path.write_text(json.dumps(manifest), encoding='utf-8')
        sibling_snapshot = inspect_snapshot(sibling)
        assert sibling_snapshot.snapshot_id != next_snapshot.snapshot_id
        official_packet(archive / 'next_score', sibling_snapshot, [1, 3, 2])
        next_poll = cohorts.poll(db, cohort_id, root=tmp_path, clock=lambda: scoring_time + timedelta(days=7))
        assert [row['status'] for row in next_poll['outcomes']] == ['evaluated']
        report = reporting.report(db, experiment)
        assert report['report_id'] != pending['report_id']
        assert report['score_sha256'] == digest(score / 'actual_results.csv')
        status = cohorts.status(db, cohort_id)
        assert status['comparison']['race_count'] == 2
        assert len(status['comparison']['race_bootstrap_rps_95']) == 2
        assert not status['target_met']
        published = dashboard.publish(db, tmp_path)
        assert len(json.loads(published.read_text(encoding='utf-8'))['experiments']) == 2


def test_registry_migration_retains_existing_runs_and_discord_reserves_before_send(frozen_forecast, monkeypatch):
    duckdb = pytest.importorskip('duckdb')
    from src.research_lab import registry, reporting

    monkeypatch.setattr(registry, 'run_worker', run_scenario)
    sent = []
    monkeypatch.setenv('F1_RESEARCH_DISCORD_WEBHOOK_URL', 'https://discord.com/api/webhooks/test/fake')
    with duckdb.connect() as db:
        db.execute('CREATE TABLE registry_version (version INTEGER PRIMARY KEY)')
        db.execute('INSERT INTO registry_version VALUES (1)')
        db.execute(registry.MIGRATIONS[0].read_text(encoding='utf-8'))
        snapshot = inspect_snapshot(frozen_forecast)
        proposal = ExperimentProposal(snapshot_id=snapshot.snapshot_id, budget=Budget(simulations_per_arm_seed=100))
        experiment, _ = registry.run_experiment(db, frozen_forecast, proposal)
        initial_hash = registry.describe(db, experiment)['result_sha256']
        registry.initialize(db)
        assert registry.describe(db, experiment)['result_sha256'] == initial_hash
        report = reporting.report(db, experiment)
        assert report['discord_preview']['allowed_mentions'] == {'parse': []}

        def fake_transport(*args, **kwargs):
            assert db.execute('SELECT status FROM research_deliveries').fetchone() == ('sending',)
            sent.append(kwargs['embeds'])
            return {'ok': False, 'status': 'url_error'}

        monkeypatch.setattr(reporting, 'post_files_to_discord', fake_transport)
        identifier = report['report_id']
        assert reporting.deliver(db, identifier)['status'] == 'uncertain'
        assert reporting.deliver(db, identifier)['existing_receipt']
        assert len(sent) == 1


def test_model_cycle_uses_bounded_design_and_records_validated_evidence(frozen_forecast, tmp_path, monkeypatch):
    duckdb = pytest.importorskip('duckdb')
    from src.research_lab import model_roles, registry, reporting

    # Test input uses a deliberately synthetic key and a mocked transport.
    fake_key = 'sk-' + 'a' * 24
    env = tmp_path / '.env.research'
    env.write_text(f'OPENAI_API_KEY={fake_key}\n', encoding='utf-8')
    answers = iter([
        ('ScenarioDesign', {'reduction_percent': 20, 'rationale': 'A bounded but measurable perturbation.'}),
        ('ScenarioReview', {'decision': 'approve', 'rationale': 'The two arms use matched inputs and seeds.'}),
        ('AnalystFocus', {'driver': 'DEF', 'metric': 'win_probability_delta'}),
    ])

    def fake_post(url, *, headers, **kwargs):
        body = kwargs['json']
        expected_schema, answer = next(answers)
        assert url == model_roles.ENDPOINT
        assert headers['Authorization'] == f'Bearer {fake_key}'
        assert str(tmp_path) not in body['input']
        assert 'OPENAI_API_KEY' not in body['input']
        assert body['text']['format']['name'] == expected_schema
        assert body['text']['format']['strict']
        assert not body['store']
        if expected_schema == 'ScenarioReview':
            evidence = json.loads(body['input'])
            assert 'same frozen inputs and seeds' in evidence['design']
            assert evidence['proposal']['reduction_percent'] == 20
        payload = {
            'status': 'completed', 'id': f'resp_{expected_schema}', 'model': 'gpt-5-mini-test',
            'output': [{'type': 'message', 'content': [{'type': 'output_text', 'text': json.dumps(answer)}]}],
            'usage': {'input_tokens': 120, 'output_tokens': 20},
        }
        return SimpleNamespace(status_code=200, json=lambda: payload)

    monkeypatch.setattr(model_roles.requests, 'post', fake_post)
    monkeypatch.setattr(registry, 'run_worker', run_scenario)
    agents = model_roles.OpenAIResearch(env)
    with duckdb.connect() as db:
        registry.initialize(db)
        result = reporting.cycle(db, frozen_forecast, agents=agents)
        assert result['author'] == 'openai_responses_v1'
        assert result['design']['reduction_percent'] == 20
        assert [row['role'] for row in result['model_calls']] == ['researcher', 'reviewer', 'analyst']
        experiment = registry.describe(db, result['experiment_id'])
        row = next(row for row in experiment['comparisons'] if row['driver'] == 'DEF')
        change = row['win_probability_delta'] * 100
        assert f'Analyst focus: DEF win probability changed by {change:+.2f} pp.' in result['findings']
        assert 'allowed_mentions' in result['discord_preview']
