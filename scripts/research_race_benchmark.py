"""Replay one frozen qualifying forecast and score it against a Workbench race result."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.race_scores import THRESHOLDS
from src.research_lab.snapshots import inspect_snapshot, load_simulation_inputs

BRIERS = ('win_brier', 'podium_brier', 'top10_brier')


def score(frame, unclassified):
    """Exact finish error is defined only for classified drivers."""
    metrics = {}
    for (column, limit), name in zip(THRESHOLDS, BRIERS):
        positive = frame.actual_position.le(limit) & ~unclassified
        probability = frame[column]
        if not probability.between(0, 1).all():
            raise ValueError(f'Invalid probabilities: {column}')
        metrics[name] = float(((probability - positive) ** 2).mean())
    metrics['threshold_rps'] = float(np.mean([metrics[name] for name in BRIERS]))
    metrics['classified_finish_mae'] = float(
        (frame.loc[~unclassified, 'avg_finish'] - frame.loc[~unclassified, 'actual_position']).abs().mean())
    return metrics


def benchmark(forecast, result, output, unclassified, classification_url=None):
    from src.research_lab.evaluation import classification

    snapshot = inspect_snapshot(forecast)
    # This reruns the archived engine at its original seed and budget and
    # rejects any mismatch in archived forecast columns used by the scores.
    features, _ = load_simulation_inputs(forecast, snapshot)
    actual, evidence = classification(result, snapshot.model_dump(mode='json'))
    frame = pd.read_csv(forecast / 'frozen' / 'simulation_summary.csv').set_index('Driver').loc[list(snapshot.roster)]
    grid = pd.to_numeric(features.set_index('Driver').loc[frame.index, 'grid_position'], errors='raise')
    if sorted(grid) != list(range(1, len(frame) + 1)):
        raise ValueError('The frozen grid must contain every position exactly once.')
    frame = frame[['avg_finish', *(name for name, _ in THRESHOLDS)]].copy()
    frame.insert(0, 'grid_position', grid.astype(int))
    frame['actual_position'] = actual

    # FastF1 can assign numeric positions to FIA "Not Classified" drivers.
    # Do not treat those ranks as official. Verify the explicitly supplied
    # list (checked by the operator against the official classification).
    excluded = frame.index.isin(unclassified)
    if set(unclassified) - set(frame.index) or excluded.all():
        raise ValueError('Invalid unclassified driver list.')
    if sorted(frame.loc[~excluded, 'actual_position']) != list(range(1, (~excluded).sum() + 1)):
        raise ValueError('Classified results must form an uninterrupted order starting at P1.')
    statuses = pd.read_csv(result / 'actual_results.csv').set_index('Driver').loc[frame.index, 'actual_status']
    if not statuses[excluded].eq('Retired').all():
        raise ValueError('Unclassified drivers must be recorded as retired in this results packet.')
    frame['actual_position'] = frame.actual_position.mask(excluded).astype('Int64')
    frame['classification'] = np.where(excluded, 'not_classified', 'classified')

    baseline = frame.assign(avg_finish=grid)
    for column, limit in THRESHOLDS:
        baseline[column] = grid.le(limit).astype(float)
    metrics = {'simulator': score(frame, excluded), 'frozen_grid_as_finish': score(baseline, excluded)}
    comparison = frame.assign(finish_error=frame.avg_finish - frame.actual_position)
    report = {
        'schema_version': 1, 'event': snapshot.event, 'year': snapshot.year, 'round': snapshot.round,
        'mode': 'retrospective replay of a prospective frozen forecast',
        'primary_score': 'threshold_rps', 'lower_is_better': True,
        'seed': snapshot.original_seed, 'simulations': snapshot.original_simulations,
        'snapshot_id': snapshot.snapshot_id, 'cutoff_utc': snapshot.cutoff_utc.isoformat(),
        'captured_at_utc': snapshot.captured_at_utc.isoformat(),
        'race_start_utc': snapshot.race_start_utc.isoformat(),
        'archive_parity_verified': True, 'drivers': len(frame), 'classified_drivers': int((~excluded).sum()),
        'unclassified_drivers': sorted(unclassified), 'official_classification_reference': classification_url,
        'classification_evidence': evidence, 'metrics': metrics,
        'winner': comparison.index[comparison.actual_position.eq(1).fillna(False)][0],
        'win_favourite': frame.win_chance.idxmax(),
        'limitations': [
            'One race checks the workflow, not general model accuracy.',
            'Win, podium and top-10 Briers use the full roster. Unclassified drivers are negative outcomes.',
            'Finish MAE uses classified drivers only. No full-position RPS is reported by this command.',
            'Frozen grid baseline predicts every driver finishes in the position they were set to start.',
        ],
    }
    output.mkdir(parents=True, exist_ok=False)
    comparison.sort_values('actual_position').to_csv(output / 'driver_scores.csv')
    (output / 'benchmark.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('forecast', type=Path)
    parser.add_argument('result', type=Path)
    parser.add_argument('--unclassified', nargs='*', required=True, metavar='DRIVER',
                        help='Pass every FIA unclassified driver code; use the flag alone if there were none.')
    parser.add_argument('--classification-url', help='Official classification checked for unclassified drivers.')
    parser.add_argument('--output', type=Path, default=Path('outputs/research_lab/benchmarks') /
                        datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    args = parser.parse_args()
    try:
        report = benchmark(args.forecast, args.result, args.output, set(args.unclassified),
                           args.classification_url)
        print(json.dumps({'output': str(args.output), **report}, indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f'Benchmark: {exc}\n')


if __name__ == '__main__':
    main()
