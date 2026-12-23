"""Offline, reconstructed one-week held-team tests. Never scores a personal lineup."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from types import SimpleNamespace

import fastf1
import numpy as np
import pandas as pd

from scripts.benchmark_grid_influence import load_archive
from scripts.sprint_fantasy_backtest import eligible_market, read_market, starting_team
from src.accuracy_benchmark import build_replay_inputs
from src.app_services.beta import completed_session_data, digest
from src.app_services.fantasy_decisions import FREE, KEEP, PAID_ALLOWED, review_lineups, transfer_comparison
from src.fantasy import add_simulated_fantasy_points, constructor_fantasy_summary
from src.fantasy_market import expected_pit_stop_points, scored_archive_records
from src.fantasy_team import market_assets
from src.model_config import fantasy_scoring_for_season
from src.simulate import simulate_races
from src.sprint import add_sprints, simulate_sprints, sprint_qualifying_grid


def held_plan(market, target, rules):
    """Draft one round earlier. Never inspect the target's prices, entrants or outcomes."""
    if target < 2 or target-1 not in market:
        raise ValueError('No previous same-season roster')
    quote = [dict(r) for r in market[target-1] if r['asset_type']=='constructor' or r['is_active']=='true']
    if any(r['round'] != target-1 or not r['price'] or r['price']<=0 for r in quote):
        raise ValueError('Invalid prior market')
    prior = [r for n in range(max(1,target-4),target-1) for r in market[n]]
    if any(r['round']>=target-1 for r in prior):
        raise ValueError('Prior points crossed the held-team cutoff')
    if not prior:
        # Opening-round baseline: use price as a ranking proxy, never final points.
        prior = [{**r,'actual_points':r['price'],'points_status':'completed'} for r in quote]
    plan = starting_team(sorted(quote,key=lambda r:r['code']), prior, rules)
    return dict(plan,free_transfers=rules['free_transfers'])


def prior_pass_model(payload, season):
    """Estimate pass counts on the preceding season only."""
    drivers, _ = scored_archive_records(payload,season)
    result = {}
    for kind, prefix in [('race',''),('sprint','sprint_')]:
        rows = [r for r in drivers if prefix+'classified' in r]
        scored = [r for r in rows if r[prefix+'classified']]
        gains = np.array([r[prefix+'positions_gained'] for r in scored])
        design = np.column_stack([np.ones(len(gains)),gains.clip(min=0),(-gains).clip(min=0)])
        obs = [r[prefix+'overtakes'] for r in scored]
        retired = [r[prefix+'overtakes'] for r in rows if not r[prefix+'classified']]
        if not retired or not obs:
            raise ValueError('No earlier season for estimating overtakes')
        coef = np.linalg.lstsq(design,obs,rcond=None)[0].clip(min=0)
        result[kind] = dict(base=coef[0],per_place_gained=coef[1],per_place_lost=coef[2],
                            not_classified=float(np.mean(retired)))
    return result


def session(path, event, cutoff, sources):
    manifest = json.loads(path.read_text(encoding='utf8'))
    if manifest['status']!='complete' or manifest['event'] != event:
        raise ValueError('Session identity or completeness mismatch')
    tables = {}
    for name, item in manifest['files'].items():
        kind = item['table']
        if kind not in ('laps','results','weather_samples','session_status'):
            continue
        file = (path.parent/name).resolve()
        if not file.is_relative_to(path.parent.resolve()) or digest(file)!=item['sha256'] or kind in tables:
            raise ValueError('Duplicate table or invalid checksum')
        sources[str(file)] = item['sha256']
        tables[kind] = pd.read_csv(file)
    laps = tables['laps']
    laps['LapTime'] = pd.to_timedelta(laps.LapTimeSeconds,unit='s')
    laps['TrackStatus'] = laps.TrackStatus.astype(str).str.removesuffix('.0')
    result = SimpleNamespace(laps=laps,results=tables['results'],weather_data=tables.get('weather_samples',pd.DataFrame()),
                             session_status=tables.get('session_status',pd.DataFrame()),
                             event=pd.Series({'RoundNumber':manifest['round'],'EventName':event}),session_info={})
    if laps.empty or result.results.empty:
        raise ValueError('Empty practice or qualifying session')
    if 'LapStartUtc' not in laps and result.session_status.empty:
        return result, 'stage_only'
    if completed_session_data(result) is not True:
        raise ValueError('No terminal session status')
    times = pd.to_datetime(laps.LapStartUtc,utc=True,format='mixed')
    origins = (times - pd.to_timedelta(laps.LapStartTimeSeconds,unit='s')).dropna()
    if origins.empty or (origins.max()-origins.min()).total_seconds()>1:
        raise ValueError('Unverified session clock')
    result.t0_date = origins.max()
    end = result.t0_date+pd.to_timedelta(result.session_status.Time.iloc[-1])
    if pd.isna(end) or end>cutoff or end < cutoff-pd.Timedelta(days=4):
        raise ValueError('Session outside decision window')
    return result, 'timed'


def evaluate(current, earlier, metadata, quote, plan, sq, rules, payload, sims, seed):
    features, track, weather = build_replay_inputs(current, earlier, metadata=metadata,n_baseline_races=5)
    opts = dict(overtaking_difficulty=track['overtaking_difficulty'], weather_modifiers=weather)
    _, _, raw = simulate_races(features,sims,seed,**opts)
    if metadata['session']=='FP1':
        raw = add_sprints(raw,simulate_sprints(features,sims,seed,sprint_grid=sq,**opts))
    pit = expected_pit_stop_points(payload,metadata['year'],dict(zip(features.Driver,features.Team)),
                                   before_round=metadata['round'])
    scored = add_simulated_fantasy_points(raw,rules)
    summary = scored.groupby(['Driver','Team'],as_index=False).fantasy_points.mean().rename(
        columns={'fantasy_points':'avg_fantasy_points'})
    teams = constructor_fantasy_summary(scored,rules,pit)
    drivers, constructors, missing = market_assets(quote,summary,teams)
    if missing or {a['code'] for a in drivers+constructors}!={r['code'] for r in quote}:
        raise ValueError('Projected market coverage mismatch')
    stage = 'SQ' if sq else metadata['session']
    forecasts = {stage:dict(drivers=drivers,constructors=constructors)}
    picks, multiplier = transfer_comparison(forecasts,plan,stage,rules=rules['team'])
    actual = {r['code']:r['actual_points'] for r in quote}
    scores = review_lineups(picks,actual,multiplier)
    return [{'policy':policy,'assets':pick['assets'],'boost':pick['boost'],
             'moves':len(pick['transfers_in']),'projected':pick['projected'][stage],
             **scores[policy]} for policy,pick in picks.items()]


def run(workspace, output, sims, seed, years):
    fastf1.Cache.offline_mode(True)
    root = Path.cwd()
    races,_,files,_,_ = load_archive(workspace,range(min(years)-1,max(years)+1))
    sessions = {}
    for path in (workspace/'data/historical_library').glob('*/detailed/*/session.json'):
        info = json.loads(path.read_text(encoding='utf8'))
        key = info['year'],info['round'],info['session']
        if key in sessions:
            raise ValueError('Duplicate session')
        sessions[key] = path
    records, excluded, markets, sources = [], [], {}, {f['path']:f['sha256'] for f in files}
    for year in years:
        payload,market,markets[year] = read_market(root,year)
        last,_,markets[year-1] = read_market(root,year-1)
        rules = dict(fantasy_scoring_for_season(year), estimated_overtakes=prior_pass_model(last,year-1))
        for event in payload['races']:
            rnd, name = int(event['roundNumber']), event['name']
            sprint = bool(event['sprint'])
            identity = dict(year=year,round=rnd,event=name,format='Sprint' if sprint else 'Standard')
            try:
                cutoff = pd.Timestamp(event['start_times']['sprint' if sprint else 'qualifying'])-pd.Timedelta(minutes=15)
                if pd.isna(cutoff) or cutoff.tzinfo is None:
                    raise ValueError('Missing deadline proxy')
                plan = held_plan(market,rnd,rules['team'])
                stages = ['FP1'] if sprint else ['FP3','FP2']
                reasons = []
                for stage in stages:
                    try:
                        current, timing = session(sessions[year,rnd,stage],name,cutoff,sources)
                        quote = eligible_market(current,market[rnd])
                        break
                    except (KeyError, ValueError) as exc:
                        reasons.append(str(exc))
                else:
                    raise ValueError(' / '.join(reasons))
                if not set(plan['current']) <= {r['code'] for r in quote}:
                    raise ValueError('Held asset missing from current market')
                sq, reason = None, None
                if sprint:
                    try:
                        qualifying, _ = session(sessions[year,rnd,'SQ'],name,cutoff,sources)
                        sq, _ = sprint_qualifying_grid(qualifying,current.results.Abbreviation.tolist(),cutoff)
                    except (KeyError,ValueError) as exc:
                        reason = str(exc)
                earlier = [r for r in races if r.key < (year,rnd)][-5:]
                if len(earlier)!=5:
                    raise ValueError('Missing historical baselines')
                values = evaluate(current,earlier,dict(year=year,round=rnd,event=name,session=stage),
                                  quote,plan,sq,rules,payload,sims,seed)
                records.append({**identity,'stage':'SQ' if sq else stage,'timing':timing,'sq_fallback':reason,
                                'cutoff_proxy':cutoff.isoformat(),'held':plan,'lineups':values,
                                'pace_history':[r.key for r in earlier]})
                print(year,rnd,stage,'scored',flush=True)
            except (ValueError,KeyError,OSError) as exc:
                excluded.append({**identity,'reason':str(exc)})
                print(year,rnd,'skipped',exc,flush=True)
    output.mkdir(parents=True,exist_ok=False)
    report = dict(mode='Reconstructed prices, synthetic prior-round teams and deadline proxies. No live validation.',
                  activated=False,seed=seed,simulations=sims,sources=sources,market_sources=markets,
                  script_sha256=digest(Path(__file__)),weekends=records,skipped=excluded)
    if records:
        frame = pd.DataFrame([{**{k:w[k] for k in ('year','round','event','format','stage','timing')},**row}
                              for w in records for row in w['lineups']])
        frame.to_csv(output/'lineups.csv',index=False)
        comparisons = frame[frame.policy.isin([FREE,PAID_ALLOWED])]
        summary = comparisons.groupby(['format','timing','policy']).gain.agg(['count','mean','sum']).reset_index()
        summary.to_csv(output/'summary.csv',index=False)
        print(summary.to_string(index=False))
    (output/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf8')
    return report


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace',type=Path,required=True)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--simulations',type=int,default=2000)
    parser.add_argument('--seed',type=int,default=42)
    args = parser.parse_args()
    destination = args.output or Path('outputs/expanded_history')/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    result = run(args.workspace,destination,args.simulations,args.seed,[2024,2025,2026])
    print(destination,len(result['weekends']),len(result['skipped']))
    raise SystemExit(0 if result['weekends'] else 1)

