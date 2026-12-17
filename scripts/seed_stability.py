"""Offline diagnostic for fixed and retirement arms of the inspected phase two study."""
import argparse
import ast
import json
from pathlib import Path

import pandas as pd

from scripts.phase_two_prelock import CARD, candidates, checked, load_archive, market, read, timestamp
from src.app_services.beta import digest, verified_snapshot
from src.fantasy import calculate_fantasy_summary, constructor_fantasy_summary
from src.fantasy_team import market_assets
from src.model_config import fantasy_scoring_for_season
from src.simulate import simulate_races

SOURCE = Path('outputs/phase_two/paired-20261216')


def rerun(workspace, output):
    protocol = read(SOURCE/'protocol.json')
    checked(CARD, protocol['inputs'][str(CARD)])
    races, venues, sources, _, _ = load_archive(workspace, [2025, 2026])
    if sources != protocol['archive']:
        raise ValueError('Archive has changed since phase two')
    rows = []
    rules = fantasy_scoring_for_season(2026)
    for week in read(CARD)['weekends']:
        if not week['decisions']:
            continue
        rnd = week['round']
        previous = [(r.sessions['R'], dict(year=r.year, round=r.round, event=r.event, venue=venues[r.key]['R']))
                    for r in races if r.key < (2026, rnd)][-30:]
        quote, _, _ = market(week)
        for stage, info in week['forecast'].items():
            print(rnd, stage, flush=True)
            folder = Path('outputs/app_runs') / info['job_id']
            frozen = folder/'frozen'
            checked(frozen/'manifest.json', info['forecast_manifest_sha256'])
            manifest = verified_snapshot(folder)
            context = manifest['context']
            if ((context['year'], context['round'], context['session']) != (2026, rnd, stage)
                    or not timestamp(context['data_cutoff_utc']) <= timestamp(manifest['created_at_utc'])
                    <= timestamp(week['cutoff']) < timestamp(week['lock'])):
                raise ValueError('Invalid archived checkpoint')
            pit_file = checked(folder/'source/fantasy_constructor_summary.csv', info['constructor_summary_sha256'])
            pit = pd.read_csv(pit_file).set_index('Team').pit_stop_points.to_dict()
            options = read(frozen/'simulation_inputs.json')
            frame = pd.read_csv(frozen/'features.csv')
            history = pd.read_csv(frozen/'baseline_race_features.csv')
            for arm, features, params in candidates(frame, history, previous, context, None):
                if arm not in ('fixed', 'retirement'):
                    continue
                for seed in protocol['seeds']:
                    summary, _, raw = simulate_races(features, n_sims=protocol['simulations'],
                                                       seed=seed, **{**options, **params})
                    summary, draws = calculate_fantasy_summary(
                        raw, summary, str(frozen/'fantasy_market_prices.csv'), rules)
                    teams = constructor_fantasy_summary(draws, rules, pit)
                    drivers, constructors, missing = market_assets(quote, summary, teams)
                    if missing or len(drivers + constructors) != len(quote):
                        raise ValueError('Incomplete market coverage')
                    rows.append(dict(job=info['job_id'], stage=stage, round=rnd, arm=arm, seed=seed,
                                     drivers=drivers, constructors=constructors))
    output.mkdir(parents=True, exist_ok=False)
    (output/'projections.json').write_text(json.dumps(rows, allow_nan=False), encoding='utf8')
    (output/'inputs.json').write_text(json.dumps({str(p):digest(p) for p in (
        CARD, SOURCE/'protocol.json', SOURCE/'scores.csv', Path(__file__), Path('scripts/phase_two_prelock.py'),
        Path('src/simulate.py'), Path('src/fantasy.py'), output/'projections.json')}, indent=2), encoding='utf8')


def review(output):
    from src.fantasy_stability import seed_stability

    for path, checksum in read(output/'inputs.json').items():
        checked(Path(path), checksum)
    original = pd.read_csv(SOURCE/'scores.csv').set_index(['job','arm','seed'])
    packets = read(output/'projections.json')
    protocol = read(SOURCE/'protocol.json')
    rows = []
    rules = fantasy_scoring_for_season(2026)['team']
    for week in read(CARD)['weekends']:
        if not week['decisions']:
            continue
        _, actual, plan = market(week)
        for stage, info in week['forecast'].items():
            for arm in ('fixed', 'retirement'):
                group = [v for v in packets if v['job']==info['job_id'] and v['arm']==arm]
                if sorted(v['seed'] for v in group) != sorted(protocol['seeds']):
                    raise ValueError('Incomplete or duplicate seeds')
                result = seed_stability({v['seed']:v for v in group}, plan or {}, rules=rules)

                def score(lineup):
                    return (sum(actual[c] for c in lineup['assets']) + lineup['transfer_penalty']
                            + (rules['boost_multiplier']-1)*actual[lineup['boost']])

                scores = []
                for seed, lineup in result['choices'].items():
                    baseline = original.loc[info['job_id'],arm,seed]
                    if (sorted(ast.literal_eval(baseline.assets)) != sorted(lineup['assets'])
                            or baseline.boost != lineup['boost'] or score(lineup) != baseline.actual_net_points):
                        raise ValueError('Seed decision differs from earlier study')
                    scores.append(score(lineup))
                rows.append(dict(round=week['round'], stage=stage, arm=arm, market=week['market_status'],
                                 mode=week['decisions'][0]['mode'], primary=stage==week['primary_stage'],
                                 pooled_net=score(result['pooled']), seed_min=min(scores), seed_max=max(scores),
                                 seed_mean=sum(scores)/len(scores), **result))
    payload = dict(inspected=True, activated=False, source=digest(Path('src/fantasy_stability.py')), results=rows)
    with (output/'report.json').open('x',encoding='utf8') as stream:
        json.dump(payload,stream,indent=2,allow_nan=False)
    table = pd.DataFrame(rows).drop(columns=['choices','pooled'])
    table.to_csv(output/'summary.csv',mode='x',index=False)
    print(table.to_string(index=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--mode',choices=['rerun','review','both'],default='both')
    args = parser.parse_args()
    if args.mode != 'review':
        if not args.workspace:
            parser.error('--workspace is required to rerun')
        rerun(args.workspace,args.output)
    if args.mode != 'rerun':
        review(args.output)
