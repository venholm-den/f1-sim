"""Local research validation, evidence-linked reports and Discord previews."""

import json
import os
from pathlib import Path
from typing import Literal

from pydantic import Field

from src.discord_post import delivery_state, post_files_to_discord, validate_message, validate_webhook_url
from .evaluation import comparison
from .model_roles import ModelCall, OpenAIResearch, ScenarioDesign, ScenarioReview
from .registry import describe, run_experiment
from .schemas import ExperimentProposal, GridLossVariant, Hash, RaceSnapshot, ResearchModel, content_id
from .snapshots import inspect_snapshot


class Hypothesis(ResearchModel):
    snapshot_id: Hash
    evidence: tuple[Hash, ...]
    statement: str
    falsification: str


class Review(ResearchModel):
    decision: Literal['approve', 'reject']
    rationale: str


class ResearchReport(ResearchModel):
    schema_version: Literal[1] = 1
    author: Literal['offline_rules_v1'] = 'offline_rules_v1'
    experiment_id: Hash
    result_sha256: Hash
    score_sha256: Hash | None = None
    cohort_id: str | None = None
    hypothesis: Hypothesis
    review: Review
    classification: Literal['scenario', 'retrospective', 'prospective']
    event: str
    findings: tuple[str, ...] = Field(min_length=1)
    limitation: str


class ModelResearchReport(ResearchReport):
    author: Literal['openai_responses_v1'] = 'openai_responses_v1'
    design: ScenarioDesign
    model_calls: tuple[ModelCall, ModelCall, ModelCall]


def research(snapshot: RaceSnapshot):
    return Hypothesis(
        snapshot_id=snapshot.snapshot_id,
        evidence=tuple(item.sha256 for item in snapshot.artifacts
                       if item.name in {'features.csv', 'simulation_inputs.json'}),
        statement='Reducing grid-loss weight changes the expected finish of at least one driver by 0.10 places.',
        falsification='All absolute expected-finish shifts averaged across paired seeds are below 0.10 places.',
    )


def review(snapshot: RaceSnapshot, hypothesis: Hypothesis, proposal: ExperimentProposal):
    known = {item.sha256 for item in snapshot.artifacts}
    if (hypothesis.snapshot_id != snapshot.snapshot_id or proposal.snapshot_id != snapshot.snapshot_id
            or not hypothesis.evidence or not set(hypothesis.evidence).issubset(known)):
        return Review(decision='reject', rationale='The proposed test has unverified snapshot references.')
    return Review(decision='approve', rationale=(
        'The arms share the frozen qualifying inputs, budget and seeds. The variant changes one parameter. '
        'This tests model sensitivity, with official classification scored separately when available.'
    ))


def report(db, experiment_id, *, agents: OpenAIResearch | None = None,
           design: ScenarioDesign | None = None, model_review: ScenarioReview | None = None):
    record = describe(db, experiment_id)
    if not record['result_sha256']:
        raise ValueError('Complete the experiment before generating a report.')
    snapshot = RaceSnapshot.model_validate_json(json.dumps(record['snapshot']))
    proposal = ExperimentProposal.model_validate_json(json.dumps(record['proposal']))
    hypothesis = research(snapshot)
    reviewed = review(snapshot, hypothesis, proposal)
    if reviewed.decision != 'approve':
        raise ValueError(reviewed.rationale)

    largest = max(record['comparisons'], key=lambda row: abs(row['expected_finish_delta']))
    delta = largest['expected_finish_delta']
    direction = 'forward' if delta < 0 else 'back'
    conclusion = 'Met' if abs(delta) >= 0.10 else 'Below'
    findings = [
        f"{largest['driver']} had the largest absolute shift, {abs(delta):.3f} places {direction} "
        f"across {largest['paired_seeds']} matched seeds.",
        f'{conclusion} the 0.10-place sensitivity threshold.',
    ]
    if agents is not None:
        if (design is None or model_review is None or model_review.decision != 'approve'
                or design.reduction_percent / 100 != proposal.variant.reduction_fraction):
            raise ValueError('The approved model design differs from the completed experiment.')
        reviewed = Review(decision=model_review.decision, rationale=model_review.rationale)
        hypothesis = hypothesis.model_copy(update={
            'statement': f'Reducing grid-loss weight by {design.reduction_percent}% changes the expected finish '
                         'of at least one driver by 0.10 places.',
        })
        focus = agents.focus(record['comparisons'])
        selected = next((row for row in record['comparisons'] if row['driver'] == focus.driver), None)
        if selected is None:
            raise ValueError('The analyst selected a driver outside the simulation roster.')
        metric = focus.metric.removesuffix('_delta').replace('_', ' ')
        findings.append(f'Analyst focus: {focus.driver} {metric} changed by {selected[focus.metric] * 100:+.2f} pp.')
    scored = db.execute('SELECT evidence FROM race_evaluations WHERE experiment_id = ?', [experiment_id]).fetchone()
    capture = db.execute('SELECT cohort_id FROM cohort_captures WHERE experiment_id = ?', [experiment_id]).fetchone()
    classification = 'prospective' if capture else 'retrospective' if scored else 'scenario'
    if scored:
        delta = comparison(db, [experiment_id], classification=classification)['mean_deltas']['rps']
        findings.append(f'Official full-field RPS changed by {delta:+.6f} (variant minus baseline).')
    limitation = ('One race contributes one paired observation. Cohort-level assessment needs additional races.'
                  if scored else 'This experiment measures sensitivity using one frozen qualifying forecast.')
    if capture and not scored:
        limitation = 'This preregistered capture is awaiting an official full-field classification.'
    fields = dict(
        experiment_id=experiment_id, result_sha256=record['result_sha256'],
        score_sha256=json.loads(scored[0])['sha256']['actual_results.csv'] if scored else None,
        cohort_id=capture[0] if capture else None, hypothesis=hypothesis, review=reviewed,
        classification=classification, event=snapshot.event, findings=tuple(findings), limitation=limitation,
    )
    artifact = ResearchReport(**fields) if agents is None else ModelResearchReport(
        **fields, design=design, model_calls=tuple(agents.calls),
    )
    report_id = content_id(artifact)
    db.execute(
        'INSERT INTO research_reports (report_id, experiment_id, report) VALUES (?, ?, ?) ON CONFLICT DO NOTHING',
        [report_id, experiment_id, artifact.model_dump_json()],
    )
    return {'report_id': report_id, **artifact.model_dump(mode='json'), 'discord_preview': preview(artifact)}


def cycle(db, forecast: Path, *, agents: OpenAIResearch | None = None):
    snapshot = inspect_snapshot(forecast)
    hypothesis = research(snapshot)
    proposal = ExperimentProposal(snapshot_id=hypothesis.snapshot_id)
    design = model_review = None
    if agents is not None:
        agents.calls.clear()
        inputs = json.loads((forecast / 'frozen' / 'simulation_inputs.json').read_text(encoding='utf-8'))
        if inspect_snapshot(forecast) != snapshot:
            raise ValueError('The frozen forecast changed while preparing model inputs.')
        facts = {
            'stage': snapshot.stage, 'driver_count': len(snapshot.roster),
            'overtaking_difficulty': float(inputs.get('overtaking_difficulty', 0.55)),
            'design': 'Only the grid-loss multiplier changes. Both arms use the same frozen inputs and seeds.',
            'seed_count': len(proposal.seeds), 'simulations_per_arm_seed': proposal.budget.simulations_per_arm_seed,
            'outcome': 'Expected finish difference of at least 0.10 places for any driver.',
        }
        design = agents.design(facts)
        model_review = agents.review(facts, design)
        if model_review.decision != 'approve':
            reason = ' '.join(model_review.rationale.split())
            raise ValueError(f'The model reviewer rejected the scenario before simulation. {reason}')
        proposal = ExperimentProposal(snapshot_id=hypothesis.snapshot_id,
                                      variant=GridLossVariant(reduction_fraction=design.reduction_percent / 100))
    assessment = review(snapshot, hypothesis, proposal)
    if assessment.decision != 'approve':
        raise ValueError(assessment.rationale)
    experiment_id, _ = run_experiment(db, forecast, proposal)
    return report(db, experiment_id, agents=agents, design=design, model_review=model_review)


def preview(artifact: ResearchReport):
    content = 'F1 Research Lab research report'
    embeds = [{
        'title': f'{artifact.event} qualifying grid sensitivity',
        'description': '\n\n'.join((*artifact.findings, artifact.limitation)),
        'footer': {'text': f'{artifact.classification.title()} | Result {artifact.result_sha256[:12]}'},
    }]
    validate_message(content, embeds)
    return {'content': content, 'embeds': embeds, 'allowed_mentions': {'parse': []}}


def deliver(db, report_id):
    record = db.execute('SELECT report FROM research_reports WHERE report_id = ?', [report_id]).fetchone()
    if record is None:
        raise ValueError('Research report ID is absent from the registry.')
    previous = db.execute('SELECT status FROM research_deliveries WHERE report_id = ?', [report_id]).fetchone()
    if previous:
        return {'report_id': report_id, 'status': previous[0], 'existing_receipt': True}
    webhook = os.environ.get('F1_RESEARCH_DISCORD_WEBHOOK_URL', '')
    validate_webhook_url(webhook)
    schema = ModelResearchReport if json.loads(record[0]).get('author') == 'openai_responses_v1' else ResearchReport
    payload = preview(schema.model_validate_json(record[0]))
    db.execute("INSERT INTO research_deliveries (report_id, status) VALUES (?, 'sending')", [report_id])
    try:
        response = post_files_to_discord(webhook, payload['content'], [], embeds=payload['embeds'])
        status = delivery_state(response)
    except Exception:
        status = 'uncertain'
    db.execute('UPDATE research_deliveries SET status = ?, delivered_at = now() WHERE report_id = ?', [status, report_id])
    return {'report_id': report_id, 'status': status, 'existing_receipt': False}
