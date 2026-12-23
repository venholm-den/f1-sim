"""Run qualifying research, score official results, and publish Workbench evidence."""

import argparse
import json
from pathlib import Path
import subprocess

from src.research_lab.schemas import Budget, ExperimentProposal, GridLossVariant
from src.research_lab.snapshots import ROOT, inspect_snapshot

DATA = ROOT / 'outputs' / 'research_lab'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('inspect', help='Verify a frozen Q forecast manifest and inputs.').add_argument(
        'forecast', type=Path, help='Forecast folder containing frozen/manifest.json.',
    )
    prelock = commands.add_parser('prelock-audit', help='Check frozen pre-lock coverage without running simulations.')
    prelock.add_argument('--workspace', type=Path, default=ROOT)
    prelock.add_argument('--calendar-workspace', type=Path, help='Workspace with the official Fantasy calendar.')
    run = commands.add_parser('run', help='Register and execute a paired grid-loss scenario.')
    run.add_argument('forecast', type=Path)
    run.add_argument('--reduction', type=float, default=0.15, help='Fraction to reduce the grid-loss multiplier.')
    run.add_argument('--seeds', type=int, nargs='+', default=[42, 123, 777])
    run.add_argument('--simulations', type=int, default=5_000, help='Simulations per arm and seed.')
    run.add_argument('--timeout', type=int, default=180, help='Maximum worker wall time in seconds.')
    run.add_argument('--verify-repeat', action='store_true', help='Recompute a completed scenario and compare hashes.')
    for name in ('show', 'export'):
        commands.add_parser(name).add_argument('experiment_id')
    cycle = commands.add_parser('cycle', help='Generate, review, run and report a research experiment.')
    cycle.add_argument('forecast', type=Path)
    cycle.add_argument('--provider', choices=('offline', 'openai'), default='offline')
    cycle.add_argument('--model', help='Override the Responses API model for the OpenAI provider.')
    commands.add_parser('report', help='Generate a report and Discord preview.').add_argument('experiment_id')
    evaluate = commands.add_parser('evaluate', help='Score both arms against an existing official score folder.')
    evaluate.add_argument('experiment_id')
    evaluate.add_argument('score_folder', type=Path)
    evaluate.add_argument('--official-forecast', type=Path, help='Verify a score linked to a different snapshot of the same race.')
    commands.add_parser('compare', help='Compare evaluated races retrospectively.').add_argument(
        'experiment_ids', nargs='+')
    register = commands.add_parser('register', help='Preregister a Q-only prospective research cohort.')
    register.add_argument('name')
    register.add_argument('--target-races', type=int, default=6)
    capture = commands.add_parser('capture', help='Run and pin an eligible pre-race Q capture.')
    capture.add_argument('cohort_id')
    capture.add_argument('forecast', type=Path)
    commands.add_parser('cohort', help='Read paired prospective evidence.').add_argument('cohort_id')
    commands.add_parser('shadow', help='Poll the local archive for preregistered captures and results.').add_argument('cohort_id')
    commands.add_parser('publish', help='Refresh the read-only Workbench evidence file.')
    commands.add_parser('deliver', help='Send one report to the separate research webhook.').add_argument('report_id')
    args = parser.parse_args(argv)
    try:
        if args.command == 'inspect':
            print(inspect_snapshot(args.forecast).model_dump_json(indent=2))
            return
        if args.command == 'prelock-audit':
            from src.research_lab.prelock import audit_prelock
            print(json.dumps(audit_prelock(args.workspace, args.calendar_workspace), indent=2))
            return
        import duckdb
        from src.research_lab import cohorts, dashboard, evaluation, registry, reporting
    except ImportError as exc:
        parser.exit(1, f'Research Lab dependencies are unavailable. See docs/autonomous-research-lab.md. {exc}\n')
    except (KeyError, ValueError, OSError) as exc:
        parser.exit(1, f'Research Lab: {exc}\n')

    try:
        database = DATA / 'research.duckdb'
        if args.command in {'show', 'export', 'compare', 'cohort'}:
            with duckdb.connect(str(database), read_only=True) as db:
                if args.command == 'show':
                    result = registry.describe(db, args.experiment_id)
                elif args.command == 'export':
                    result = registry.export_comparisons(db, args.experiment_id, DATA / 'experiments')
                elif args.command == 'compare':
                    result = evaluation.comparison(db, args.experiment_ids)
                else:
                    result = cohorts.status(db, args.cohort_id)
        else:
            DATA.mkdir(parents=True, exist_ok=True)
            with duckdb.connect(str(database)) as db:
                registry.initialize(db)
                if args.command == 'run':
                    snapshot = inspect_snapshot(args.forecast)
                    proposal = ExperimentProposal(
                        snapshot_id=snapshot.snapshot_id, variant=GridLossVariant(reduction_fraction=args.reduction),
                        seeds=tuple(args.seeds), budget=Budget(
                            simulations_per_arm_seed=args.simulations, max_runtime_seconds=args.timeout,
                        ),
                    )
                    experiment_id, state = registry.run_experiment(
                        db, args.forecast, proposal, verify_repeat=args.verify_repeat,
                    )
                    result = {'experiment_id': experiment_id, 'status': state}
                elif args.command == 'cycle':
                    agents = None
                    if args.provider == 'openai':
                        from src.research_lab.model_roles import DEFAULT_MODEL, OpenAIResearch
                        agents = OpenAIResearch(ROOT / '.env.research', args.model or DEFAULT_MODEL)
                    elif args.model:
                        raise ValueError('--model requires --provider openai.')
                    result = reporting.cycle(db, args.forecast, agents=agents)
                elif args.command == 'report':
                    result = reporting.report(db, args.experiment_id)
                elif args.command == 'evaluate':
                    evaluation.evaluate(db, args.experiment_id, args.score_folder, official_forecast=args.official_forecast)
                    result = reporting.report(db, args.experiment_id)
                elif args.command == 'register':
                    result = {'cohort_id': cohorts.register(db, args.name, target_races=args.target_races)}
                elif args.command == 'capture':
                    result = reporting.report(db, cohorts.capture(db, args.cohort_id, args.forecast))
                elif args.command == 'shadow':
                    result = cohorts.poll(db, args.cohort_id)
                elif args.command == 'deliver':
                    result = reporting.deliver(db, args.report_id)
                else:
                    result = {'status': 'published'}
                if args.command != 'deliver':
                    result['dashboard'] = str(dashboard.publish(db, DATA))
        print(json.dumps(result, default=str, indent=2, allow_nan=False))
    except (KeyError, ValueError, OSError, duckdb.Error, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f'Research Lab: {exc}\n')


if __name__ == '__main__':
    main()
