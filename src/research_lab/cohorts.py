"""Append-only preregistration and pre-race capture for isolated Q research."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from uuid import uuid4

from pydantic import Field

from src.inspection_ledger import discover_reports, inspected_race_keys
from src.stage_ensemble_benchmark import digest
from .evaluation import comparison, evaluate
from .registry import execution_provenance, run_experiment
from .schemas import Budget, ExperimentProposal, GridLossVariant, ResearchModel
from .snapshots import ROOT, inspect_snapshot

MIN_LEAD_HOURS = 48


class CohortProtocol(ResearchModel):
    name: str = Field(min_length=1, max_length=100)
    scenario: ExperimentProposal
    target_races: int = Field(default=6, ge=6, le=30)
    minimum_race_lead_hours: int = Field(default=MIN_LEAD_HOURS, ge=MIN_LEAD_HOURS)


def protocol_provenance():
    files = ('src/research_lab/cohorts.py', 'src/research_lab/evaluation.py', 'src/race_scores.py',
             'src/promotion_evidence.py', 'src/inspection_ledger.py', 'src/result_status.py')
    return {'simulation': execution_provenance(), 'method': {name: digest(ROOT / name) for name in files}}


def register(db, name, *, target_races=6, now=None, root=ROOT):
    # Use the same validated grid-loss protocol as the offline cycle. Capture
    # supplies the real snapshot identity when the next eligible Q arrives.
    protocol = CohortProtocol(name=name.strip(), scenario=ExperimentProposal(snapshot_id='0' * 64),
                              target_races=target_races)
    checked_at = now or datetime.now(timezone.utc)
    paths = discover_reports(root)
    hashes = {str(path.relative_to(root)): digest(path) for path in paths}
    known = inspected_race_keys(paths)
    for (source,) in db.execute('SELECT snapshots.spec FROM snapshots JOIN experiments USING (snapshot_id) '
                               'JOIN race_evaluations USING (experiment_id)').fetchall():
        snapshot = json.loads(source)
        known.add((snapshot['year'], snapshot['round']))
    if hashes != {str(path.relative_to(root)): digest(path) for path in paths}:
        raise ValueError('An inspection report changed during preregistration.')
    cohort_id = uuid4().hex
    db.execute('INSERT INTO cohorts VALUES (?, ?, ?, ?, ?)', [
        cohort_id, checked_at, protocol.model_dump_json(), json.dumps(protocol_provenance()),
        json.dumps({'races': sorted(known), 'sha256': hashes}),
    ])
    return cohort_id


def get_cohort(db, cohort_id):
    entry = db.execute('SELECT registered_at, protocol, provenance, inspection FROM cohorts WHERE cohort_id = ?',
                       [cohort_id]).fetchone()
    if entry is None:
        raise ValueError('Research cohort ID is absent from the registry.')
    timestamp, raw_protocol, raw_provenance, raw_inspection = entry
    return timestamp, CohortProtocol.model_validate_json(raw_protocol), json.loads(raw_provenance), json.loads(raw_inspection)


def capture(db, cohort_id, forecast: Path, *, clock=None):
    clock = clock or (lambda: datetime.now(timezone.utc))
    registered, protocol, provenance, inspection = get_cohort(db, cohort_id)
    snapshot = inspect_snapshot(forecast)
    race = (snapshot.year, snapshot.round)
    previous = db.execute(
        'SELECT experiment_id, snapshot_id FROM cohort_captures JOIN experiments USING (experiment_id) '
        'WHERE cohort_id = ? AND year = ? AND round = ?', [cohort_id, *race],
    ).fetchone()
    if previous:
        if previous[1] != snapshot.snapshot_id:
            raise ValueError('This cohort already has a paired run for the race.')
        return previous[0]
    if not registered < snapshot.cutoff_utc <= snapshot.captured_at_utc <= clock() < snapshot.race_start_utc:
        raise ValueError('Preregister before the Q snapshot cutoff and capture the pair before the race.')
    if registered > snapshot.race_start_utc - timedelta(hours=protocol.minimum_race_lead_hours):
        raise ValueError('Preregistration requires at least 48 hours before the scheduled race start.')
    if list(race) in inspection['races']:
        raise ValueError('The inspection ledger already contains this race.')
    if db.execute(
        "SELECT 1 FROM race_evaluations JOIN experiments USING (experiment_id) JOIN snapshots USING (snapshot_id) "
        "WHERE json_extract(snapshots.spec, '$.year')::INTEGER = ? "
        "AND json_extract(snapshots.spec, '$.round')::INTEGER = ? LIMIT 1", list(race),
    ).fetchone():
        raise ValueError('The lab has already evaluated this race.')
    if protocol_provenance() != provenance:
        raise ValueError('Execution provenance differs from the registered protocol.')
    proposal = protocol.scenario.model_copy(update={'snapshot_id': snapshot.snapshot_id})
    experiment_id, _ = run_experiment(db, forecast, proposal)
    captured_at = clock()
    if captured_at >= snapshot.race_start_utc:
        raise ValueError('The worker completed after race start. The run is available as a scenario.')
    db.execute('INSERT INTO cohort_captures VALUES (?, ?, ?, ?, ?)',
               [cohort_id, *race, experiment_id, captured_at])
    return experiment_id


def status(db, cohort_id):
    registered, protocol, _, inspection = get_cohort(db, cohort_id)
    captures = db.execute(
        'SELECT year, round, experiment_id, captured_at, evaluated_at IS NOT NULL '
        'FROM cohort_captures LEFT JOIN race_evaluations USING (experiment_id) '
        'WHERE cohort_id = ? ORDER BY year, round', [cohort_id],
    ).fetchall()
    summary = comparison(db, [row[2] for row in captures if row[4]], classification='prospective')
    return {'cohort_id': cohort_id, 'name': protocol.name, 'registered_at': registered.isoformat(),
            'target_races': protocol.target_races, 'inspected_at_registration': len(inspection['races']),
            'captures': [dict(year=year, round=number, experiment_id=identifier,
                              captured_at=captured.isoformat(), evaluated=evaluated)
                         for year, number, identifier, captured, evaluated in captures],
            'comparison': summary, 'target_met': summary['race_count'] >= protocol.target_races}


def poll(db, cohort_id, *, root=ROOT, clock=None):
    """Consume completed forecast artifacts from the existing app archive."""
    clock = clock or (lambda: datetime.now(timezone.utc))
    registered, protocol, _, inspection = get_cohort(db, cohort_id)
    already = status(db, cohort_id)['captures']
    captured = {(row['year'], row['round']) for row in already}
    outcomes = []
    from .reporting import report

    archive = root / 'outputs' / 'app_runs'
    candidates = []
    anchors = {}
    for manifest in sorted(archive.glob('*/frozen/manifest.json')):
        try:
            record = json.loads(manifest.read_text(encoding='utf-8'))
            context = record['context']
            if record.get('category') != 'prospective':
                continue
            race = (context['year'], context['round'])
            anchors[digest(manifest)] = (race, manifest.parent.parent)
            if context.get('session') != 'Q':
                continue
            start = datetime.fromisoformat(context['race_start_utc'])
            cutoff = datetime.fromisoformat(context['data_cutoff_utc'])
            frozen = datetime.fromisoformat(record['created_at_utc'])
            lead = timedelta(hours=protocol.minimum_race_lead_hours)
            if (race not in captured and list(race) not in inspection['races']
                    and registered <= start - lead and registered < cutoff <= frozen <= clock() < start):
                candidates.append((frozen, race, manifest.parent.parent))
        except (KeyError, OSError, TypeError, ValueError):
            continue
    for _, race, forecast in sorted(candidates):
        if race in captured:
            continue
        try:
            identifier = capture(db, cohort_id, forecast, clock=clock)
        except (KeyError, OSError, TypeError, ValueError) as exc:
            outcomes.append({'race': race, 'status': 'capture_blocked', 'detail': str(exc)})
            continue
        captured.add(race)
        artifact = report(db, identifier)
        outcomes.append({'race': race, 'status': 'captured', 'report_id': artifact['report_id']})

    pending = {(year, number): identifier for year, number, identifier in db.execute(
        'SELECT year, round, experiment_id FROM cohort_captures '
        'LEFT JOIN race_evaluations USING (experiment_id) WHERE cohort_id = ? AND evaluated_at IS NULL',
        [cohort_id],
    ).fetchall()}
    for source in sorted(archive.glob('*/score.json')):
        try:
            anchor_id = json.loads(source.read_text(encoding='utf-8')).get('snapshot_sha256')
        except (OSError, ValueError):
            continue
        anchor = anchors.get(anchor_id)
        if anchor is None or anchor[0] not in pending:
            continue
        race, official_forecast = anchor
        identifier = pending[race]
        try:
            evaluate(db, identifier, source.parent, official_forecast=official_forecast, now=clock())
        except (KeyError, OSError, ValueError) as exc:
            outcomes.append({'experiment_id': identifier, 'status': 'score_blocked', 'detail': str(exc)})
            continue
        pending.pop(race)
        artifact = report(db, identifier)
        outcomes.append({'experiment_id': identifier, 'status': 'evaluated', 'report_id': artifact['report_id']})
    return {'outcomes': outcomes, 'cohort': status(db, cohort_id)}
