"""Offline rolling practice forecasts for qualifying order and race outcomes."""
import argparse
import json
from pathlib import Path

import fastf1
import pandas as pd

from scripts.expanded_history import session, read_market, digest, load_archive
from scripts.retirement_decision_study import (
    apply_retirement_risk, attach_retirement_progress, grid_offsets, shrink,
)
from src.accuracy_benchmark import build_replay_inputs
from src.accuracy_candidates import single_pace_blend
from src.feature_ablation_benchmark import evaluate_with_dnf
from src.features import build_driver_features
from src.venues import venue_for_context
from src.simulate import simulate_races


def recent_grid(frame, prior, key):
    """Give up to half the rank weight to earlier qualifying, shrinking sparse histories."""
    if any(r.key >= key for r in prior) or len({r.key for r in prior}) != len(prior):
        raise ValueError('Expected unique earlier race keys')
    if not frame.grid_source.eq('estimated_model_grid').all():
        raise ValueError('Practice model grid required')
    ranks = []
    for race in prior[-5:]:
        if 'Q' in race.sessions:
            results = race.sessions['Q'].results.set_index('Abbreviation')
            ranks.append(1 + (results.Position - 1) * (len(frame)-1) / (len(results)-1))
    if not ranks:
        return frame.copy()
    history = pd.concat(ranks, axis=1).reindex(frame.Driver)
    history.index = frame.index
    score = (frame.grid_position * 5 + history.sum(axis=1)) / (5 + history.count(axis=1))
    order = score.sort_values(kind='stable').index
    grid = pd.Series(range(1, len(order)+1), index=order)
    return frame.assign(grid_position=grid, estimated_grid_position=grid)


def quali_error(frame, qualifying):
    if qualifying is None:
        return None
    actual = qualifying.results.set_index('Abbreviation').Position
    if set(actual.index) != set(frame.Driver) or sorted(actual) != list(range(1, len(frame)+1)):
        return None
    return (frame.Driver.map(actual) - frame.grid_position).abs().mean()


def forecast(current, prior, venues, meta):
    if len(prior) < 30:
        raise ValueError('Need 30 earlier races')
    meta = dict(meta, venue=venue_for_context(meta, session=current))
    base, track, weather = build_replay_inputs(current, prior, metadata=meta, n_baseline_races=5)
    history = [(r.sessions['R'], dict(year=r.year, round=r.round, event=r.event, venue=venues[r.key]['R']))
               for r in prior[-30:]]
    risk = attach_retirement_progress(apply_retirement_risk(base, history, meta), history, meta)
    arms = dict(control=base, recent_q=recent_grid(base, prior, (meta['year'],meta['round'])),
                single_pace=single_pace_blend(base, meta['session']),
                retirement=risk, grid_band=shrink(risk,grid_offsets(history,meta)))
    return arms, dict(overtaking_difficulty=track['overtaking_difficulty'], weather_modifiers=weather)


def pace_error(frame, observed):
    usable = observed[observed.clean_laps >= 5]
    matched = frame[['Driver','race_pace_score']].merge(
        usable[['Driver','relative_pace']], on='Driver', validate='one_to_one')
    if len(matched) < 10:
        return None
    return (matched.race_pace_score.rank() - matched.relative_pace.rank()).abs().mean()


def score(arms, options, race, simulations):
    rows = []
    actual = race.sessions['R'].results
    if sorted(actual.Position) != list(range(1,len(actual)+1)):
        raise ValueError('Race classification incomplete')
    observed = build_driver_features(race.sessions['R'].laps)
    for arm, frame in arms.items():
        pace_mae = pace_error(frame, observed) if not observed.empty else None
        q_mae = quali_error(frame, race.sessions.get('Q'))
        mode = 'completed_laps_v1' if arm in ('retirement','grid_band') else 'legacy'
        for seed in [42,123,777]:
            summary, _, _ = simulate_races(frame, simulations, seed, retirement_classification=mode, **options)
            metrics, _ = evaluate_with_dnf(summary, actual)
            rows.append(dict(arm=arm, seed=seed, q_mae=q_mae, pace_mae=pace_mae, **metrics))
    return rows


def run(workspace, output, simulations):
    fastf1.Cache.offline_mode(True)
    races, venues, files, failures, audit = load_archive(workspace, range(2022,2027))
    lookup = {race.key:race for race in races}
    sources = {row['path']:row['sha256'] for row in files}
    practice = {}
    for path in (workspace/'data/historical_library').glob('*/detailed/*/session.json'):
        info = json.loads(path.read_text(encoding='utf8'))
        key = info['year'],info['round'],info['session']
        if key in practice:
            raise ValueError('Duplicate session')
        practice[key] = path
        if key[0] in range(2022,2027):
            sources[str(path)] = digest(path)
    rows, skips, markets = [], [], {}
    for year in range(2024,2027):
        payload, _, markets[year] = read_market(Path.cwd(),year)
        for event in payload['races']:
            rnd, name, sprint = int(event['roundNumber']),event['name'],bool(event['sprint'])
            identity = dict(year=year, round=rnd, event=name, format='Sprint' if sprint else 'Standard')
            try:
                race = lookup[year,rnd]
                if race.event != name:
                    raise ValueError('Event mismatch')
                cutoff = pd.Timestamp(event['start_times']['sprint' if sprint else 'qualifying'])-pd.Timedelta(minutes=15)
                if pd.isna(cutoff) or cutoff.tzinfo is None:
                    raise ValueError('Missing deadline proxy')
                errors = []
                for stage in (['FP1'] if sprint else ['FP3','FP2']):
                    try:
                        current, timing = session(practice[year,rnd,stage],name,cutoff,sources)
                        break
                    except (KeyError,ValueError) as exc:
                        errors.append(str(exc))
                else:
                    raise ValueError(str(errors))
                prior = [r for r in races if r.key < race.key][-30:]
                meta = dict(year=year,round=rnd,event=name,session=stage)
                arms, options = forecast(current,prior,venues,meta)
                results = score(arms,options,race,simulations)
                rows.extend(dict(**identity,timing=timing,stage=stage,cutoff=cutoff.isoformat(),
                                 prior_start=prior[0].key,prior_end=prior[-1].key,**row) for row in results)
                print(year,rnd,'scored',flush=True)
            except (KeyError,ValueError) as exc:
                skips.append(dict(**identity,reason=str(exc)))
                print(year,rnd,exc,flush=True)
    if not rows:
        raise ValueError('No matched episodes')
    output.mkdir(parents=True,exist_ok=False)
    frame = pd.DataFrame(rows)
    frame.to_csv(output/'seeds.csv',index=False)
    events = frame.groupby(['timing','format','year','round','event','stage','arm'],as_index=False).mean(numeric_only=True).drop(columns='seed')
    events.to_csv(output/'events.csv',index=False)
    for name, keys in [('summary',['timing','format','arm']),('annual',['timing','format','year','arm'])]:
        group = events.groupby(keys)
        table = group[['q_mae','pace_mae','finish_mae','loss','win_brier','podium_brier','top10_brier','dnf_brier']].mean()
        table['races'] = group.size()
        table['pace_races'] = group.pace_mae.count()
        table['qualifying'] = group.q_mae.count()
        table.to_csv(output/(name+'.csv'))
    code = [Path(__file__),Path('scripts/retirement_decision_study.py'),Path('scripts/expanded_history.py'),
            Path('scripts/benchmark_grid_influence.py'),*Path('src').glob('*.py')]
    protocol = dict(activated=False,simulations=simulations,skipped=skips,archive_failures=failures,
                    sources=sources,markets=markets,q_audit=audit,code={str(p):digest(p) for p in code})
    (output/'protocol.json').write_text(json.dumps(protocol,indent=2),encoding='utf8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--simulations',type=int,default=1000)
    args = parser.parse_args()
    run(args.workspace,args.output,args.simulations)

