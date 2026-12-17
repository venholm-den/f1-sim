"""Offline paired diagnostic on the five December scorecard weekends, never a promotion."""
import argparse
import json
from pathlib import Path
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from scripts.benchmark_grid_influence import load_archive
from scripts.prelock_fantasy_backtest import held_plan, score_arm, timestamp, read
from src.app_services.beta import verified_snapshot, digest
from src.fantasy import calculate_fantasy_summary, constructor_fantasy_summary
from src.fantasy_team import market_assets
from src.model import _prepare_baseline_features
from src.model_config import fantasy_scoring_for_season
from src.race_scores import race_scores
from src.retirement_progress import attach_retirement_progress
from src.retirement_risk import apply_retirement_risk
from src.simulate import simulate_races

CARD = Path('outputs/fantasy_season_scorecard/20261211T004002575619Z/report.json')


def robust_pace(frame, history):
    """Shrink low-count historical gaps toward a well-sampled teammate or field."""
    hist = history.copy()
    valid = hist.relative_pace.where(hist.clean_laps >= 10)
    groups = [hist.source_year, hist.source_round]
    reference = valid.groupby(groups+[hist.Team]).transform('median')
    reference = reference.fillna(valid.groupby(groups).transform('median'))
    weight = (hist.clean_laps / 10).clip(0, 1)
    hist['relative_pace'] += (reference-hist.relative_pace).fillna(0) * (1-weight)
    def baseline(data):
        return _prepare_baseline_features(data).set_index('Driver').baseline_relative_pace
    delta = frame.Driver.map(baseline(hist)-baseline(history)).fillna(0) * (1-frame.current_weight)
    out = frame.copy()
    out['race_pace_score'] = (frame.race_pace_score + delta).clip(lower=0)
    out['long_run_pace_score'] += out.race_pace_score - frame.race_pace_score
    return out


def checked(path, sha):
    if digest(path) != sha:
        raise ValueError(f'Input checksum changed: {path}')
    return path


def market(week):
    def rows(item):
        path = Path('data/fantasy_market/captures')/item['capture']/'rows.csv'
        return pd.read_csv(checked(path, item['rows_sha256']))
    quote = rows(week['quote'])
    quote = quote[quote.is_active.eq(True)]
    actual = quote[['asset_type','asset_id','code']].merge(
        rows(week['results'])[['asset_type','asset_id','actual_points']],
        on=['asset_type','asset_id'], how='left', validate='1:1')
    if actual.actual_points.isna().any() or actual.code.duplicated().any():
        raise ValueError('Incomplete or ambiguous scores')
    decision, = week['decisions']
    plan = None
    if decision['slot']:
        _, path, plan = held_plan(Path.cwd(), week, timestamp(week['lock']), timestamp(week['cutoff']),
                                  team_slot=decision['slot'])
        checked(path, decision['held_plan_sha256'])
    return quote.to_dict('records'), actual.set_index('code').actual_points.to_dict(), plan


def candidates(frame, hist, previous, context, practice):
    if not frame.grid_source.eq('estimated_model_grid').all():
        raise ValueError('Only pre-qualifying estimated grids are eligible')
    risk = apply_retirement_risk(frame, previous, context)
    distance = attach_retirement_progress(risk, previous, context)
    if not distance.retirement_progress_observations.iloc[0]:
        raise ValueError('No earlier retirement distances')
    progress = dict(retirement_classification='completed_laps_v1')
    sampled = dict(sample_estimated_grid=True)
    linked = dict(**sampled, qualifying_race_link_seconds=.5)
    yield 'fixed', frame, {}
    yield 'retirement', distance, progress
    yield 'robust_pace', robust_pace(frame,hist), {}
    yield 'sampled', frame, sampled
    yield 'linked', frame, linked
    if practice:
        center = frame.Driver.map(practice)
        if center.isna().any():
            raise ValueError('Missing practice prediction')
        yield 'practice', frame.assign(qualifying_position=center), linked
        yield 'combined', robust_pace(distance,hist).assign(qualifying_position=center), {**linked,**progress}


def evaluate(frame, options, frozen, actual, prices, pit, seed, sims):
    summary, matrix, raw = simulate_races(frame, n_sims=sims, seed=seed, **options)
    scores = {}
    if set(summary.Driver)==set(actual.Driver):
        scores = race_scores(summary,matrix,raw,actual)
        observed = actual.set_index('Driver').actual_dnf.map({True:1.,False:0.})
        scores['dnf_brier'] = ((summary.set_index('Driver').dnf_chance-observed)**2).mean()
    rules = fantasy_scoring_for_season(2026)
    drivers, draws = calculate_fantasy_summary(raw, summary, str(frozen/'fantasy_market_prices.csv'), rules)
    constructors = constructor_fantasy_summary(draws, rules, pit)
    quote, points, plan = prices
    ds, cs, missing = market_assets(quote, drivers, constructors)
    if missing or {a['code'] for a in ds+cs} != set(points):
        raise ValueError('Forecast does not cover active market')
    pick = score_arm(ds,cs,points,rules['team'],plan)
    return {**scores, **{key:pick[key] for key in ('driver_points_mae','constructor_points_mae',
            'actual_net_points','boost','assets','transfer_penalty')}, 'expected_dnf':summary.dnf_chance.sum()}


def run(workspace, output, sims=2000, seeds=(42,123,777)):
    races, venues, sources, failures, _ = load_archive(workspace,[2025,2026])
    result_files = {}
    for path in Path('outputs/app_runs').glob('*/actual_results.csv'):
        job = read(path.parent/'job.json')
        if job.get('status')=='completed' and job.get('kind')=='score':
            result_files[tuple(job['race_key'])] = path
    results = []
    evidence = {str(CARD):digest(CARD), str(Path(__file__)):digest(Path(__file__))}
    for week in read(CARD)['weekends']:
        if not week['decisions']:
            continue
        rnd = week['round']
        previous = [(r.sessions['R'],dict(year=r.year,round=r.round,event=r.event,venue=venues[r.key]['R']))
                    for r in races if r.key < (2026,rnd)][-30:]
        outcome = result_files[2026,week['event']]
        evidence[str(outcome)] = digest(outcome)
        actual = pd.read_csv(outcome).rename(columns={'actual_position':'Position'})
        prices = market(week)
        for stage, info in week['forecast'].items():
            job = info['job_id']
            folder = Path('outputs/app_runs')/job
            frozen = folder/'frozen'
            checked(frozen/'manifest.json',info['forecast_manifest_sha256'])
            source = verified_snapshot(folder)
            context = source['context']
            if (context['round']!=rnd or context['session']!=stage or
                    not timestamp(context['data_cutoff_utc']) <= timestamp(source['created_at_utc']) <= timestamp(week['cutoff'])):
                raise ValueError('Invalid checkpoint')
            pit_path = checked(folder/'source/fantasy_constructor_summary.csv',info['constructor_summary_sha256'])
            pit = pd.read_csv(pit_path).set_index('Team').pit_stop_points.to_dict()
            frame = pd.read_csv(frozen/'features.csv')
            hist = pd.read_csv(frozen/'baseline_race_features.csv')
            options = read(frozen/'simulation_inputs.json')
            practice = None
            packet = Path('outputs/practice_grid_trial/prospective')/(job+'.json')
            if packet.exists():
                data = read(packet)
                if (data['source_manifest_sha256']!=info['forecast_manifest_sha256'] or data['context']!=context
                        or timestamp(data['available_at_utc'])>timestamp(week['cutoff'])):
                    raise ValueError('Invalid practice forecast')
                evidence[str(packet)] = digest(packet)
                practice = {c:x['expected_position'] for c,x in data['arms']['practice_grid']['qualifying'].items()}
            print(rnd,stage,flush=True)
            for name, features, params in candidates(frame,hist,previous,context,practice):
                for seed in seeds:
                    scores = evaluate(features,{**options,**params},frozen,actual,prices,pit,seed,sims)
                    results.append(dict(round=rnd,stage=stage,job=job,primary=stage==week['primary_stage'],
                                        history=len(previous),arm=name,seed=seed,**scores))
    output.mkdir(parents=True,exist_ok=False)
    rows = pd.DataFrame(results)
    rows.to_csv(output/'scores.csv',index=False)
    report = dict(mode='Inspected retrospective inputs, current engine, no prospective evidence',
                  activated=False, seeds=seeds, simulations=sims, inputs=evidence, archive=sources,
                  archive_exclusions=failures, source={str(p):digest(p) for p in Path('src').rglob('*.py')})
    (output/'protocol.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    return rows


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace',type=Path,required=True)
    parser.add_argument('--simulations',type=int,default=2000)
    parser.add_argument('--output',type=Path)
    args = parser.parse_args()
    output = args.output or Path('outputs/phase_two')/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    print(run(args.workspace,output,args.simulations).shape,output)
