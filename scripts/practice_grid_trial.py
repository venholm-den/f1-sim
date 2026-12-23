"""Fit a chronological qualifying-order challenger and capture a pre-lock grid shadow."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

from src.app_services.automation_feed import forecast_feed
from src.app_services.beta import digest, verified_snapshot
from src.app_services.prediction_trials import simulation_inputs
from src.fantasy import calculate_fantasy_summary, constructor_fantasy_summary
from src.fantasy_market import instant
from src.features import _prepare_laps
from src.grid_penalties import sample_grids
from src.model_config import fantasy_scoring_for_season
from src.simulate import simulate_races


STAGES = ('FP1', 'FP2', 'FP3')
KEYS = ['Year', 'Round', 'Event']
HISTORY = Path('outputs/prediction_data/20261010-enrichment-v4')
OUTPUT = Path('outputs/practice_grid_trial')
FIT_MINIMUM = 5
SEASON = 2026
OFFICIAL_Q = {
    22: (1301, 'qatar', 'QATAR GRAND PRIX'),
    23: (1302, 'abu-dhabi', 'ABU DHABI GRAND PRIX'),
}


def short_runs(laps):
    """Find clean early-tyre laps and compare one best lap per nearby peer."""
    columns = ['Driver', 'Compound', 'LapStartTimeSeconds', 'LapTimeSeconds', 'Stint', 'TyreLife']
    ready = _prepare_laps(laps)
    ready = ready.loc[ready.CleanPushLap & ready.Deleted.notna()
                      & ready.TrackStatus.astype(str).isin({'1', '1.0'})
                      & ready.Compound.isin({'SOFT', 'MEDIUM', 'HARD'})
                      & ready.TyreLife.between(1, 5), columns].dropna()
    if ready.empty:
        return pd.DataFrame(columns=['Driver', 'gap', 'attempts', 'peers'])
    comparisons = []
    for _, cohort in ready.groupby('Compound'):
        for row in cohort.itertuples():
            peers = cohort.loc[cohort.Driver.ne(row.Driver)
                               & cohort.LapStartTimeSeconds.sub(row.LapStartTimeSeconds).abs().le(600)
                               & cohort.TyreLife.sub(row.TyreLife).abs().le(2)]
            peer_times = peers.groupby('Driver').LapTimeSeconds.min()
            if len(peer_times) < 3:
                continue
            median = peer_times.median()
            gap = (row.LapTimeSeconds / median - 1) * 100
            if abs(gap) <= 5:
                comparisons.append((row.Driver, row.Stint, gap, len(peer_times)))
    frame = pd.DataFrame(comparisons, columns=['Driver', 'Stint', 'gap', 'peers'])
    rows = []
    for driver, group in frame.groupby('Driver'):
        best = group.sort_values('gap').drop_duplicates('Stint').head(3)
        rows.append({'Driver': driver, 'gap': float(best.gap.median()), 'attempts': len(best),
                     'peers': float(best.peers.median())})
    return pd.DataFrame(rows, columns=['Driver', 'gap', 'attempts', 'peers'])


def _prior(roster, previous):
    history = previous.tail(200).groupby('Driver').tail(5)
    team = roster.Team.map(history.groupby('Team').target.mean()).fillna(.5)
    recent = history.groupby('Driver').target.agg(['mean', 'count'])
    driver = roster.Driver.map(recent['mean']).fillna(team)
    count = roster.Driver.map(recent['count']).fillna(0)
    return (driver * count + team * 2) / (count + 2)


def _design(roster, previous, sessions, stage):
    matrix = pd.DataFrame({'prior': _prior(roster, previous).to_numpy()}, index=roster.Driver)
    for code in STAGES[:STAGES.index(stage) + 1]:
        data = sessions.get(code, pd.DataFrame(columns=['Driver', 'gap', 'attempts', 'peers'])).set_index('Driver')
        data = data.reindex(matrix.index)
        quality = (data.attempts.div(3).clip(upper=1) * data.peers.div(8).clip(upper=1)).fillna(0)
        matrix[code] = data.gap.clip(-2.5, 2.5).fillna(0) * quality
        matrix[f'{code}_quality'] = quality
    return matrix.astype(float)


def _rank(values):
    return pd.Series(values).rank(method='first').to_numpy(dtype=int)


def _training(archive):
    q = pd.read_csv(archive / 'fastf1_race_results.csv').query('Session == "Q" and Year == @SEASON')
    q = q.rename(columns={'Abbreviation': 'Driver', 'TeamName': 'Team'})
    laps = pd.read_csv(archive / 'fastf1_laps.csv', low_memory=False).query('Year == @SEASON')
    prior = pd.DataFrame(columns=['Driver', 'Team', 'target'])
    rows = {code: [] for code in STAGES}
    for key, race in q.groupby(KEYS, sort=True):
        positions = race.Position
        if len(race) < 18 or race.Driver.duplicated().any() or sorted(positions) != list(range(1, len(race) + 1)):
            continue
        race = race.sort_values('Driver').copy()
        race['target'] = (race.Position - 1) / (len(race) - 1)
        weekend = laps.loc[laps.Round.eq(key[1]) & laps.Event.eq(key[2])].copy()
        weekend['utc'] = pd.to_datetime(weekend.LapStartUtc, utc=True, errors='coerce', format='mixed')
        q_start = weekend.loc[weekend.Session.eq('Q'), 'utc'].min()
        sprint = weekend.Session.isin({'SQ', 'S'}).any()
        if pd.notna(q_start) and not sprint and not prior.empty:
            features = {}
            for code in STAGES:
                practice = weekend[weekend.Session.eq(code)]
                if practice.empty or practice.utc.isna().any() or practice.utc.max() >= q_start:
                    continue
                features[code] = short_runs(practice)
                design = _design(race, prior, features, code)
                if design[f'{code}_quality'].gt(0).sum() >= len(race) * .6:
                    rows[code].append((str(key[2]), design, race.target.to_numpy()))
        outcome = race[['Driver', 'Team', 'target']]
        prior = outcome if prior.empty else pd.concat([prior, outcome], ignore_index=True)
    return rows, prior


def _fit(packets):
    return Ridge(alpha=10).fit(pd.concat([p[1] for p in packets]), np.concatenate([p[2] for p in packets]))


def fit(root):
    from scripts.fp3_fantasy_shadow import _publish
    if any((root/OUTPUT/'prospective').glob('*.json')):
        raise ValueError('This trial has prospective captures; use a new trial version to refit.')
    archive = root / HISTORY
    rows, prior = _training(archive)
    models = {}
    for code, packets in rows.items():
        if len(packets) <= FIT_MINIMUM:
            continue
        folds, residuals = [], []
        for i in range(FIT_MINIMUM, len(packets)):
            event, x, target = packets[i]
            prediction = _fit(packets[:i]).predict(x)
            actual = _rank(target)
            reference = _rank(x.prior)
            candidate = _rank(prediction)
            residuals.extend(target - prediction)
            folds.append({'event': event, 'drivers': len(x),
                          'prior_rank_mae': float(np.mean(abs(reference - actual))),
                          'candidate_rank_mae': float(np.mean(abs(candidate - actual)))})
        trained = _fit(packets)
        models[code] = {'columns': list(trained.feature_names_in_), 'coef': trained.coef_.tolist(),
                        'intercept': float(trained.intercept_), 'residual_sd': float(np.std(residuals)),
                        'development_events': [p[0] for p in packets], 'rolling_origin': folds}
    if not models:
        raise ValueError('No stage has enough 2026 qualifying and practice coverage.')
    _publish(root/OUTPUT, '2026_archive_fit', {
        'algorithm_sha256': digest(Path(__file__)), 'season': SEASON, 'through_round': 16,
        'sources': {n: digest(archive/n) for n in ('fastf1_laps.csv', 'fastf1_race_results.csv')},
        'models': models, 'prior': prior.to_dict('records'),
        'limitations': ['Targets are full numeric FastF1 qualifying classification, not Q1 time.',
                        'Chronological results are archive diagnostics. The reference is historical form.'],
    })
    return {code: len(params['development_events']) for code, params in models.items()}


def _practice(root, context, now, lock):
    key = f"{context['year']}_{context['round']:02}_{context['session']}"
    for path in sorted((root/'outputs/practice_collection'/key).glob('*/manifest.json')):
        data = json.loads(path.read_text(encoding='utf-8'))
        captured = instant(data['captured_at_utc'])
        if data['context'] != context or not captured or captured > now or captured >= lock:
            continue
        folder = path.parent
        for name in ('laps.csv', 'collection.json'):
            if digest(folder/name) != data['files'][name]:
                raise ValueError('Practice packet failed verification.')
        evidence = json.loads((folder/'collection.json').read_text(encoding='utf-8'))
        eligible = {row['session'] for row in evidence['sessions']
                    if row['status'] == 'completed' and row['eligible_pre_qualifying']}
        laps = pd.read_csv(folder/'laps.csv', low_memory=False)
        if not eligible or 'Session' not in laps:
            continue
        return ({code: short_runs(group) for code, group in laps[laps.Session.isin(eligible)].groupby('Session')},
                digest(path))
    return {}, None


def capture(root, runtime):
    from scripts.fp3_fantasy_shadow import SIMULATIONS, _lock, _publish, _quote
    out = root / OUTPUT
    model_path = out/'2026_archive_fit.json'
    model = json.loads(model_path.read_text(encoding='utf-8'))
    if model['algorithm_sha256'] != digest(Path(__file__)):
        raise ValueError('The qualifying model must be refitted after an algorithm change.')
    events = []
    for run in forecast_feed(root, str(root))['runs']:
        stage = run['context']['session']
        if stage not in model['models'] or run['category'] != 'prospective':
            continue
        folder = Path(run['id'])
        if (out/'prospective'/f'{folder.name}.json').exists():
            continue
        try:
            manifest = verified_snapshot(folder)
            context = manifest['context']
            if context['year'] != model['season'] or context['round'] <= model['through_round']:
                continue
            lock = _lock(root, context)
            now = datetime.now(timezone.utc)
            if now >= lock or instant(manifest['created_at_utc']) >= lock:
                continue
            if {'SQ', 'S'} & set(context['available_sessions']):
                continue
            sessions, practice_sha = _practice(root, context, now, lock)
            if stage not in sessions:
                events.append({'job': folder.name, 'status': 'waiting_for_practice'})
                continue
            if digest(runtime/'src/fantasy.py') != manifest['model_source_hashes'].get('fantasy.py'):
                raise ValueError('Fantasy scoring source differs from frozen forecast.')
            features, options, origin = simulation_inputs(runtime, folder, manifest)
            if (not features.grid_source.eq('estimated_model_grid').all() or options.get('agent_settings')
                    or options.get('sample_estimated_grid')):
                raise ValueError('The practice grid comparison requires the aggregate estimated-grid engine.')
            params = model['models'][stage]
            design = _design(features[['Driver', 'Team']], pd.DataFrame(model['prior']), sessions, stage)
            coverage = int(design[f'{stage}_quality'].gt(0).sum())
            if coverage < len(features) * .6:
                events.append({'job': folder.name, 'status': 'insufficient_coverage', 'drivers': coverage})
                continue
            center = np.clip(params['intercept'] + design[params['columns']].to_numpy() @ params['coef'], 0, 1)
            candidate = features.assign(qualifying_position=1 + center * (len(features) - 1))
            config = json.loads((folder/'frozen/forecast_config.json').read_text(encoding='utf-8'))
            seed = int(config['run']['random_seed'])
            rule = fantasy_scoring_for_season(context['year'])
            pit = pd.read_csv(folder/'source/fantasy_constructor_summary.csv').set_index('Team').pit_stop_points.to_dict()
            arms = {}
            for name, frame, spread in [('fixed_grid', features, None), ('sampled_grid', features, 2.0),
                                        ('practice_grid', candidate, max(.5, params['residual_sd'] * (len(features)-1)))]:
                def sampler(qualifying, places, back, n_sims, rng_seed):
                    return sample_grids(qualifying, places, back, n_sims, rng_seed, spread_positions=spread)
                with patch('src.grid_penalties.sample_grids', sampler):
                    summary, _, raw = simulate_races(frame, n_sims=SIMULATIONS, seed=seed,
                                                     **{**options, 'sample_estimated_grid': spread is not None})
                drivers, scored = calculate_fantasy_summary(raw, summary, prices_path=str(folder/'frozen/fantasy_market_prices.csv'), scoring=rule)
                constructors = constructor_fantasy_summary(scored, rule, pit)
                order = raw.get('qualifying_position', raw.grid_position)
                q = order.groupby(raw.Driver).mean()
                distribution = pd.crosstab(raw.Driver, order, normalize='index')
                arms[name] = {
                    'grid_spread': spread,
                    'qualifying': {code: {'expected_position': float(q.loc[code]),
                                          'position_probability': list(map(float, distribution.loc[code].reindex(range(1,len(features)+1),fill_value=0)))}
                                   for code in q.index},
                    'drivers': drivers[['Driver', 'Team', 'avg_fantasy_points', 'avg_quali_points',
                                        'avg_finish', 'dnf_chance', 'win_chance', 'podium_chance',
                                        'points_chance']].to_dict('records'),
                    'constructors': constructors[['Team','avg_constructor_points']].to_dict('records'),
                }
            quote, price_at = _quote(root, context['year'], context['round'], min(now, lock))
            done = datetime.now(timezone.utc)
            if done >= lock:
                raise ValueError('Candidate finished after Fantasy lock.')
            _publish(out/'prospective', folder.name, {
                'context': context, 'source_manifest_sha256': digest(folder/'frozen/manifest.json'),
                'practice_manifest_sha256': practice_sha, 'model_sha256': digest(model_path),
                'input_origin': origin, 'available_at_utc': done.isoformat(), 'lock_utc': lock.isoformat(),
                'matched_drivers': coverage, 'field_size': len(features), 'seed': seed, 'simulations': SIMULATIONS,
                'price_at': price_at, 'quote': [{k:r[k] for k in ('asset_type','asset_id','code','name','price')} for r in quote],
                'arms': arms,
            })
            events.append({'job': folder.name, 'status': 'captured', 'drivers': coverage})
        except (KeyError, OSError, ValueError) as exc:
            events.append({'job': folder.name, 'status': 'unavailable', 'reason': str(exc)})
    return events


def _official_positions(folder, context):
    import requests
    from scripts.audit_qualifying_classifications import complete_numeric_positions, parse_classification

    round_number = context['round']
    if context['year'] != SEASON or round_number not in OFFICIAL_Q:
        return None, None
    result_id, slug, title = OFFICIAL_Q[round_number]
    path = folder / f'{context["year"]}_{round_number}_qualifying.html'
    url = f'https://www.formula1.com/en/results/{SEASON}/races/{result_id}/{slug}/qualifying'
    if not path.exists():
        response = requests.get(url, timeout=20)
        response.raise_for_status()
        text = response.content.decode('utf-8')
    else:
        text = path.read_text(encoding='utf-8')
    table, _ = parse_classification(text, SEASON, title)
    if not path.exists():
        folder.mkdir(parents=True, exist_ok=True)
        with path.open('x', encoding='utf-8') as handle:
            handle.write(text)
    evidence = {'url': url, 'sha256': digest(path)}
    if not complete_numeric_positions(table):
        return None, evidence
    codes = table.OfficialDriver.str.extract(r'([A-Z]{3})$')[0]
    if codes.isna().any() or codes.duplicated().any():
        return None, evidence
    return dict(zip(codes, table.OfficialPosition.astype(int))), evidence


def _qualifying_score(prediction, actual):
    if not actual or set(prediction) != set(actual):
        return None
    codes = sorted(actual)
    positions = np.asarray([actual[code] for code in codes])
    probs = np.asarray([prediction[code]['position_probability'] for code in codes])
    expected = np.asarray([prediction[code]['expected_position'] for code in codes])
    cumulative = np.cumsum(probs, axis=1)
    truth = positions[:, None] <= np.arange(1, len(codes) + 1)
    return {'rank_mae': float(np.mean(abs(_rank(expected) - positions))),
            'position_rps': float(np.mean((cumulative[:, :-1] - truth[:, :-1]) ** 2)),
            'pole_brier': float(np.mean((cumulative[:, 0] - truth[:, 0]) ** 2)),
            'q3_brier': float(np.mean((cumulative[:, 9] - truth[:, 9]) ** 2))}


def _fantasy_score(arm, quote, actual):
    from src.fantasy_market import number
    from src.fantasy_team import market_assets, pick_teams

    drivers, constructors = pd.DataFrame(arm['drivers']), pd.DataFrame(arm['constructors'])
    points = {r['asset_id']: number(r['actual_points']) for r in actual}
    driver_points = {r['code']: points[r['asset_id']] for r in actual
                     if r['asset_type'] == 'driver' and r['is_active'].lower() in {'true', '1'}}
    observed = drivers.Driver.map(driver_points)
    result = {}
    if observed.notna().all():
        result['driver_mae'] = float(drivers.avg_fantasy_points.sub(observed).abs().mean())
    if quote:
        pool, teams, missing = market_assets(quote, drivers, constructors)
        quote_points = {r['code']: points.get(r['asset_id']) for r in quote}
        if not missing and len(teams) == len(constructors) and len(pool) == len(drivers):
            team, = pick_teams(pool, teams, budget=100, top=1)
            selection = [a['code'] for a in team['drivers'] + team['constructors']]
            if all(quote_points.get(code) is not None for code in selection):
                boosted = quote_points[team['boost']]
                result.update(team_actual=sum(quote_points[code] for code in selection) + boosted,
                              boost=team['boost'], boost_regret=max(quote_points[a['code']] for a in team['drivers']) - boosted)
    return result or None


def _race_results(root):
    results = {}
    for path in sorted((root/'outputs/app_runs').glob('*/job.json')):
        job = json.loads(path.read_text(encoding='utf-8'))
        if job.get('kind') != 'score' or job.get('status') != 'completed' or not job.get('race_key'):
            continue
        actual = path.parent/'actual_results.csv'
        if actual.is_file():
            results[tuple(job['race_key'])] = actual
    return results


def _race_score(drivers, source):
    from src.app_services.beta import score_frames
    if source is None:
        return None
    predictions, actual = pd.DataFrame(drivers), pd.read_csv(source)
    if set(predictions.Driver) != set(actual.Driver):
        return None
    metrics, _ = score_frames(predictions, actual)
    return {**metrics, 'actual_results_sha256': digest(source)}


def review(root, statuses):
    from requests import RequestException
    from scripts.fp3_fantasy_shadow import _actual, _publish
    from src.fantasy_market import history

    out = root/OUTPUT
    rows, _, _ = history(root)
    race_results = _race_results(root)
    result, classifications = [], {}
    now = datetime.now(timezone.utc)
    for path in sorted((out/'prospective').glob('*.json')):
        record = json.loads(path.read_text(encoding='utf-8'))
        context = record['context']
        actual = _actual(rows, context)
        lock = instant(record['lock_utc'])
        q, evidence, reason = None, None, None
        if actual and now >= lock:
            key = (context['year'], context['round'])
            if key not in classifications:
                try:
                    order, source = _official_positions(out/'results', context)
                    classifications[key] = (order, source, None if order else 'No full numeric qualifying field.')
                except (OSError, ValueError, RequestException) as exc:
                    classifications[key] = (None, None, type(exc).__name__)
            q, evidence, reason = classifications[key]
        result.append({'job': path.stem, 'context': context,
                       'minutes_to_lock': (lock - instant(record['available_at_utc'])).total_seconds() / 60,
                       'matched_drivers': record['matched_drivers'], 'qualifying_source': evidence,
                       'qualifying_status': reason, 'completed_fantasy': bool(actual),
                       'scores': {name: {'qualifying': _qualifying_score(arm['qualifying'], q),
                                         'race': _race_score(arm['drivers'], race_results.get((context['year'], context['event']))),
                                         'fantasy': _fantasy_score(arm, record['quote'], actual) if actual else None}
                                  for name, arm in record['arms'].items()}})
    _publish(out, 'latest_review', {'checked_at_utc': now.isoformat(), 'capture_status': statuses, 'records': result})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, required=True)
    parser.add_argument('--fit', action='store_true')
    args = parser.parse_args()
    root = args.workspace.resolve()
    if args.fit:
        print(json.dumps(fit(root)))
    else:
        statuses = capture(root, Path.cwd())
        review(root, statuses)
        print(json.dumps(statuses))
