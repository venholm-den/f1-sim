"""Score matched runs against a verified official classification packet."""

from datetime import datetime, timedelta, timezone
from io import BytesIO
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.promotion_evidence import paired_races, power_table
from src.race_scores import ranked_probability_score, position_log_score
from src.result_status import classify_result_status
from src.app_services.beta import verified_snapshot
from src.stage_ensemble_benchmark import digest
from .registry import describe

METRICS = ('rps', 'log_score', 'finish_mae', 'threshold_rps', 'win_brier', 'podium_brier', 'top10_brier')


def classification(folder: Path, snapshot, *, official_forecast=None, now=None):
    names = ('score.json', 'actual_results.csv', 'score_comparison.csv')
    files = {name: (folder / name).read_bytes() for name in names}
    score = json.loads(files['score.json'])
    official_id = score['snapshot_sha256']
    if official_id != snapshot['snapshot_id']:
        if official_forecast is None:
            raise ValueError('Classification packet belongs to a different frozen forecast.')
        manifest = verified_snapshot(official_forecast)
        context = manifest['context']
        if (digest(official_forecast / 'frozen' / 'manifest.json') != official_id
                or manifest['category'] != 'prospective'
                or any(context[key] != snapshot[key] for key in ('year', 'round', 'event'))
                or datetime.fromisoformat(context['race_start_utc']) != datetime.fromisoformat(snapshot['race_start_utc'])):
            raise ValueError('The official classification anchor differs from the experiment race.')
    if score.get('category') != 'prospective':
        raise ValueError('Classification packet belongs to a different frozen forecast.')
    evaluated = datetime.fromisoformat(score['evaluated_at_utc'])
    race_start = datetime.fromisoformat(snapshot['race_start_utc'])
    if evaluated.tzinfo is None or not race_start + timedelta(hours=8) <= evaluated <= (
        now or datetime.now(timezone.utc)
    ):
        raise ValueError('Classification packet was not issued in the post-race scoring window.')
    results = pd.read_csv(BytesIO(files['actual_results.csv']))
    comparison = pd.read_csv(BytesIO(files['score_comparison.csv']))
    drivers = snapshot['roster']
    statuses = results.actual_status.fillna('').str.strip().str.lower()
    excluded = statuses.map(classify_result_status).isin({'did_not_start', 'disqualified'})
    if (score.get('unscored_drivers') or not results.actual_result_source.eq('fastf1_results').all()
            or excluded.any() or statuses.isin({'', 'not classified', 'nc', 'n/c'}).any()):
        raise ValueError('An official full-field race classification is required.')
    ordered = []
    for frame in (results, comparison):
        if frame.Driver.duplicated().any() or set(frame.Driver) != set(drivers):
            raise ValueError('Classification does not match the full frozen roster.')
        positions = pd.to_numeric(frame.set_index('Driver').loc[drivers, 'actual_position'], errors='coerce')
        if sorted(positions) != list(range(1, len(drivers) + 1)):
            raise ValueError('A complete official finishing order is required.')
        ordered.append(positions.to_numpy(int))
    if not np.array_equal(*ordered) or score['drivers'] != len(drivers):
        raise ValueError('Classification and official score packet disagree.')
    return ordered[0], {
        'snapshot_id': snapshot['snapshot_id'], 'official_snapshot_id': official_id,
        'official_evaluated_at': evaluated.isoformat(),
        'source': 'fastf1_results', 'sha256': {name: sha256(data).hexdigest() for name, data in files.items()},
    }


def evaluate(db, experiment_id, score_folder, *, official_forecast=None, now=None):
    experiment = describe(db, experiment_id)
    if not experiment['result_sha256']:
        raise ValueError('Complete the scenario before scoring it.')
    snapshot = experiment['snapshot']
    actual, evidence = classification(score_folder, snapshot, official_forecast=official_forecast, now=now)
    previous = db.execute('SELECT evidence, seed_scores FROM race_evaluations WHERE experiment_id = ?',
                          [experiment_id]).fetchone()
    if previous:
        if json.loads(previous[0]) != evidence:
            raise ValueError('A different classification packet was already registered for this experiment.')
        return json.loads(previous[1])
    pinned = db.execute(
        'SELECT provenance FROM cohort_captures JOIN cohorts USING (cohort_id) WHERE experiment_id = ?',
        [experiment_id],
    ).fetchone()
    if pinned:
        from .cohorts import protocol_provenance
        if protocol_provenance()['method'] != json.loads(pinned[0])['method']:
            raise ValueError('The scoring methodology differs from the registered cohort.')
    forecasts = db.execute(
        'SELECT arm, seed, driver, expected_finish, position_probabilities '
        'FROM driver_results WHERE experiment_id = ? ORDER BY arm, seed, driver', [experiment_id],
    ).df()
    rows = []
    for (arm, seed), drivers in forecasts.groupby(['arm', 'seed']):
        if list(drivers.driver) != snapshot['roster']:
            raise ValueError('Simulation and official classification rosters differ.')
        probabilities = np.stack(drivers.position_probabilities)
        briers = [float(np.mean((probabilities[:, :k].sum(axis=1) - (actual <= k)) ** 2))
                  for k in (1, 3, 10)]
        rows.append({
            'year': snapshot['year'], 'round': snapshot['round'], 'arm': arm, 'seed': int(seed),
            'rps': ranked_probability_score(probabilities, actual),
            'log_score': position_log_score(probabilities, actual),
            'finish_mae': float(np.mean(np.abs(drivers.expected_finish - actual))),
            'threshold_rps': float(np.mean(briers)), **dict(zip(METRICS[-3:], briers)),
        })
    db.execute(
        'INSERT INTO race_evaluations (experiment_id, evidence, seed_scores) VALUES (?, ?, ?)',
        [experiment_id, json.dumps(evidence), json.dumps(rows, allow_nan=False)],
    )
    return rows


def comparison(db, experiment_ids, *, classification='retrospective'):
    rows, races = [], set()
    protocol = None
    for experiment_id in experiment_ids:
        entry = db.execute(
            'SELECT experiment.spec, seed_scores, experiment.execution_provenance FROM race_evaluations '
            'JOIN experiments experiment USING (experiment_id) WHERE experiment_id = ?', [experiment_id],
        ).fetchone()
        if entry is None:
            raise ValueError(f'Experiment {experiment_id} has no official evaluation.')
        specification = json.loads(entry[0])
        signature = (specification['variant'], specification['seeds'], specification['budget']['simulations_per_arm_seed'],
                     json.loads(entry[2]))
        run_scores = json.loads(entry[1])
        race = (run_scores[0]['year'], run_scores[0]['round'])
        if race in races or (protocol is not None and signature != protocol):
            raise ValueError('Comparison requires distinct races and a common scenario protocol and source.')
        protocol = signature
        races.add(race)
        rows.extend(run_scores)
    summary = {'classification': classification, 'primary_metric': 'rps', 'race_count': len(races),
               'paired_races': [], 'mean_deltas': {}, 'race_bootstrap_rps_95': None,
               'paired_seed_rps_mean_mc_se': None, 'power': []}
    if not rows:
        return summary
    keys = ('year', 'round')
    seed_rows = pd.DataFrame(rows)
    pairs = paired_races(seed_rows, 'variant', 'baseline', race_keys=keys)
    paired_seeds = seed_rows.pivot(index=[*keys, 'seed'], columns='arm', values='rps')
    seed_means = (paired_seeds.variant - paired_seeds.baseline).groupby('seed').mean()
    if len(seed_means) > 1:
        summary['paired_seed_rps_mean_mc_se'] = float(seed_means.std() / np.sqrt(len(seed_means)))
    summary['paired_races'] = pairs.to_dict('records')
    summary['mean_deltas'] = {metric: float(pairs[f'{metric}_delta'].mean()) for metric in METRICS}
    if len(pairs) > 1:
        random = np.random.default_rng(20261122)
        deltas = pairs.rps_delta.to_numpy()
        samples = random.choice(deltas, size=(4_000, len(deltas)), replace=True).mean(axis=1)
        summary['race_bootstrap_rps_95'] = list(np.quantile(samples, [0.025, 0.975]))
        summary['power'] = json.loads(power_table(pairs[['rps_delta']]).to_json(orient='records'))
    return summary
