"""Publish a read-only snapshot for Workbench without loading DuckDB there."""

import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from .cohorts import status
from .registry import describe


def publish(db, directory: Path):
    reports = []
    for (report_id, raw) in db.execute(
        'SELECT report_id, report FROM research_reports ORDER BY created_at DESC, report_id LIMIT 60',
    ).fetchall():
        reports.append({'report_id': report_id, **json.loads(raw)})
    experiments = []
    for (identifier,) in db.execute(
        'SELECT experiment_id FROM completed_results JOIN experiments USING (experiment_id) '
        'ORDER BY created_at DESC, experiment_id LIMIT 40',
    ).fetchall():
        record = describe(db, identifier)
        snapshot = record['snapshot']
        experiments.append({
            'experiment_id': identifier, 'event': snapshot['event'], 'year': snapshot['year'],
            'stage': snapshot['stage'], 'cutoff': snapshot['cutoff_utc'], 'result_sha256': record['result_sha256'],
            'reduction_fraction': record['proposal']['variant']['reduction_fraction'],
            'run_count': len(record['runs']), 'comparisons': record['comparisons'],
        })
    cohorts = [
        status(db, identifier) for (identifier,) in db.execute(
            'SELECT cohort_id FROM cohorts ORDER BY registered_at DESC, cohort_id LIMIT 20',
        ).fetchall()
    ]
    payload = {'schema_version': 1, 'experiments': experiments, 'reports': reports, 'cohorts': cohorts}
    directory.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode='w', encoding='utf-8', dir=directory, suffix='.tmp', delete=False) as handle:
        temporary = Path(handle.name)
        try:
            json.dump(payload, handle, allow_nan=False, separators=(',', ':'))
        except Exception:
            handle.close()
            temporary.unlink(missing_ok=True)
            raise
    destination = directory / 'dashboard.json'
    try:
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination
