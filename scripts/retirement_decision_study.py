"""Inspect pre-lock retirement risk and the decisions it changes. Offline only."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.benchmark_grid_influence import load_archive
from scripts.phase_two_prelock import CARD, checked, market
from scripts.prelock_fantasy_backtest import read, timestamp, score_arm
from src.app_services.beta import digest, verified_snapshot
from src.fantasy import calculate_fantasy_summary, constructor_fantasy_summary
from src.fantasy_team import market_assets
from src.model_config import fantasy_scoring_for_season
from src.race_scores import race_scores
from src.result_status import retirement_outcome
from src.retirement_progress import attach_retirement_progress
from src.retirement_risk import apply_retirement_risk
from src.simulate import simulate_races

COMPONENTS = ['avg_quali_points', 'avg_finish_fantasy_points', 'avg_position_change_points',
              'avg_overtake_points', 'avg_fastest_lap_points', 'avg_dotd_points', 'avg_dnf_penalty']
RULES = fantasy_scoring_for_season(2026)


def grid_offsets(previous, context):
    """Earlier official start thirds, shrunk with 50 pseudo-starters per group."""
    keys = [(meta['year'], meta['round']) for _, meta in previous]
    if len(set(keys)) != len(keys) or any(k >= (context['year'],context['round']) for k in keys):
        raise ValueError('History must be unique and earlier than the forecast')
    starts = np.zeros(3)
    exits = np.zeros(3)
    for session, _ in previous:
        rows = session.results
        grid = pd.to_numeric(rows.GridPosition, errors='coerce')
        if grid[grid.gt(0)].duplicated().any():
            continue
        for row, pos in zip(rows.itertuples(), grid):
            label = retirement_outcome(row)
            if pd.isna(label) or not 1 <= pos <= len(rows) or int(pos) != pos:
                continue
            band = int(3 * (pos-1) // len(rows))
            starts[band] += 1
            exits[band] += label
    if not starts.min():
        raise ValueError('No prior starting-grid evidence for a field third')
    rate = exits.sum()/starts.sum()
    return (exits - starts*rate)/(starts+50)


def shrink(frame, offsets=None):
    """Retain the estimated field risk but halve the spread of driver/team estimates."""
    p = frame.reliability_score
    adjusted = (p + p.mean()) / 2
    if offsets is not None:
        if sorted(frame.grid_position) != list(range(1,len(frame)+1)):
            raise ValueError('Requires a complete estimated grid')
        thirds = ((frame.grid_position-1)*3 // len(frame)).astype(int)
        delta = offsets[thirds.to_numpy()] * frame.grid_confidence.clip(0,1)
        adjusted += delta - delta.mean()
    adjusted = adjusted.clip(.005,.30)
    return frame.assign(reliability_score=adjusted, dnf_prob=adjusted)


def components(drivers, constructors, cs):
    values = drivers.set_index('Driver')[COMPONENTS].copy()
    values['qualifying_bonus'] = values['pit_stop'] = 0.
    totals = drivers.groupby('Team')[COMPONENTS].sum()
    totals['avg_dotd_points'] = 0.
    meta = constructors.set_index('Team')
    totals['qualifying_bonus'] = meta.avg_teamwork_points
    totals['pit_stop'] = meta.pit_stop_points
    totals.index = totals.index.map({row['team']:row['code'] for row in cs})
    return pd.concat([values,totals],verify_integrity=True)


def lineup_components(pick, values):
    total = values.loc[pick['assets']].sum() + values.loc[pick['boost']]
    total['transfer_penalty'] = pick['transfer_penalty']
    return total


def compare(base, new, original, updated, points):
    """Hold the pair of rosters fixed and explain how projections reversed their order."""
    before = lineup_components(new, original)-lineup_components(base, original)
    after = lineup_components(new, updated)-lineup_components(base, updated)
    delta = {}
    for side in ('drivers','constructors'):
        delta[side] = sum(points[c] for c in new[side])-sum(points[c] for c in base[side])
    delta['boost'] = points[new['boost']]-points[base['boost']]
    delta['fees'] = new['transfer_penalty']-base['transfer_penalty']
    if not np.isclose(sum(delta.values()),new['actual_net_points']-base['actual_net_points']):
        raise ValueError('Realised points decomposition failed')
    return dict(net_delta=sum(delta.values()), old_margin=before.sum(), new_margin=after.sum(),
                **{f'actual_{k}_delta':v for k,v in delta.items()},
                **{f'shift_{k}':v for k,v in (after-before).items()})


def project(features, options, frozen, prices, pit, observed, sims, seed):
    summary, matrix, raw = simulate_races(features,n_sims=sims,seed=seed,**options)
    scores = {}
    if set(observed.Driver)==set(summary.Driver):
        scores = race_scores(summary,matrix,raw,observed)
        truth = observed.set_index('Driver').actual_dnf.map({True:1.,False:0.})
        scores['dnf_brier'] = ((summary.set_index('Driver').dnf_chance-truth)**2).mean()
    drivers, draws = calculate_fantasy_summary(raw,summary,str(frozen/'fantasy_market_prices.csv'),RULES)
    constructors = constructor_fantasy_summary(draws,RULES,pit)
    quote, points, plan = prices
    ds,cs,missing = market_assets(quote,drivers,constructors)
    if missing or {a['code'] for a in ds+cs} != set(points):
        raise ValueError('Incomplete market')
    values = components(drivers,constructors,cs)
    for a in ds+cs:
        if not np.isclose(values.loc[a['code']].sum(),a['points']):
            raise ValueError('Asset components do not reconcile')
    pick = score_arm(ds,cs,points,RULES['team'],plan)
    pick['constructors'] = sorted(set(pick['assets'])-set(pick['drivers']))
    scores.update(expected_dnf=summary.dnf_chance.sum(),expected_nc=drivers.avg_dnf_penalty.sum()/RULES['dnf_penalty'])
    return pick,values,scores


def run(workspace, output, sims=5000, seeds=(42,123,777)):
    if sims < 100 or not seeds or len(set(seeds))!=len(seeds):
        raise ValueError('Use at least 100 draws and distinct seeds')
    races,venues,sources,failures,_ = load_archive(workspace,[2025,2026])
    evidence = {str(p):digest(p) for p in [CARD,Path(__file__),Path('scripts/phase_two_prelock.py'),
                Path('scripts/prelock_fantasy_backtest.py'),*Path('src').glob('*.py')]}
    results = []
    for week in read(CARD)['weekends']:
        if not week['decisions'] or week['market_status']!='ready':
            continue
        rnd = week['round']
        previous = [(r.sessions['R'],dict(year=r.year,round=r.round,event=r.event,venue=venues[r.key]['R']))
                    for r in races if r.key<(2026,rnd)][-30:]
        if len(previous)!=30:
            raise ValueError('Requires 30 earlier races')
        files = []
        for path in sorted(Path('outputs/app_runs').glob('*/actual_results.csv')):
            job = read(path.parent/'job.json')
            if (job.get('kind')=='score' and job.get('status')=='completed'
                    and job.get('race_key')==[2026,week['event']]):
                files.append(path)
        outcome, = files
        evidence[str(outcome)] = digest(outcome)
        observed = pd.read_csv(outcome).rename(columns={'actual_position':'Position'})
        prices = market(week)
        for stage,info in week['forecast'].items():
            folder = Path('outputs/app_runs')/info['job_id']
            frozen = folder/'frozen'
            checked(frozen/'manifest.json',info['forecast_manifest_sha256'])
            source = verified_snapshot(folder)
            context = source['context']
            if (stage not in ('FP2','FP3') or source['category']!='prospective'
                    or (context['year'],context['round'],context['event'],context['session'])!=(2026,rnd,week['event'],stage)
                    or not timestamp(context['data_cutoff_utc']) <= timestamp(source['created_at_utc']) <= timestamp(week['cutoff']) < timestamp(week['lock'])):
                raise ValueError('Invalid checkpoint')
            pit_path = checked(folder/'source/fantasy_constructor_summary.csv',info['constructor_summary_sha256'])
            pit = pd.read_csv(pit_path).set_index('Team').pit_stop_points.to_dict()
            frame = pd.read_csv(frozen/'features.csv')
            options = read(frozen/'simulation_inputs.json')
            risk = attach_retirement_progress(apply_retirement_risk(frame, previous,context),previous,context)
            offsets = grid_offsets(previous,context)
            arms = dict(fixed=frame,retirement=risk,partial_pool=shrink(risk),grid_band=shrink(risk,offsets))
            print(rnd,stage,offsets,flush=True)
            for seed in seeds:
                for name,features in arms.items():
                    params = options if name=='fixed' else dict(options,retirement_classification='completed_laps_v1')
                    pick,values,scores = project(features,params,frozen,prices,pit,observed,sims,seed)
                    if name=='fixed':
                        base,original = pick,values
                    result = compare(base,pick,original,values,prices[1])
                    results.append(dict(round=rnd,stage=stage,primary=stage==week['primary_stage'],
                                        arm=name,seed=seed,job=folder.name,**scores,**result,
                                        **{k:pick[k] for k in ('assets','boost','actual_net_points','driver_points_mae','constructor_points_mae')}))
    df = pd.DataFrame(results)
    output.mkdir(parents=True,exist_ok=False)
    df.to_csv(output/'decisions.csv',index=False)
    metrics = ['net_delta','actual_drivers_delta','actual_constructors_delta','actual_boost_delta',
               'driver_points_mae','constructor_points_mae','finish_mae','dnf_brier','rps','threshold_rps',
               'expected_dnf','expected_nc']
    means = df.groupby(['stage','round','arm'],as_index=False)[metrics].mean()
    summary = means.groupby(['stage','arm'])[metrics].mean()
    summary['drafts'] = means.groupby(['stage','arm']).size()
    summary['race_scores'] = means.groupby(['stage','arm']).rps.count()
    summary.to_csv(output/'summary.csv')
    (output/'protocol.json').write_text(json.dumps(dict(activated=False, fresh_races=0, simulations=sims,
        seeds=seeds,inputs=evidence,archive=sources,archive_failures=failures,
        scope='Retrospective, non-stale standard drafts. Mexico race metrics excluded for roster mismatch.'),
        indent=2),encoding='utf8')
    print(summary.round(5).to_string())


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace',type=Path,required=True)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--simulations',type=int,default=5000)
    args = parser.parse_args()
    destination = args.output or Path('outputs/retirement_decisions')/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    run(args.workspace,destination,args.simulations)
