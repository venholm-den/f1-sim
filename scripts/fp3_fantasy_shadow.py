"""Capture and score an isolated FP3 grid-sampling shadow from frozen forecasts."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

import pandas as pd

from src.app_services.automation_feed import forecast_feed
from src.app_services.beta import digest, verified_snapshot
from src.app_services.prediction_trials import simulation_inputs
from src.fantasy import calculate_fantasy_summary, constructor_fantasy_summary
from src.fantasy_market import (_capture_rows, archive_root, fantasy_lock_session, history, instant, latest_tools_payload,
                                number, official_weekends, utc_now)
from src.fantasy_team import market_assets, pick_teams
from src.model_config import fantasy_scoring_for_season
from src.simulate import simulate_races


ARMS = ('fixed_grid', 'sampled_grid')
SIMULATIONS = 10_000
COMPONENTS = {
    'avg_overtake_points': ('overtakes',),
    'avg_dotd_points': ('dotdPoints',),
    'avg_dnf_penalty': ('notClassifiedPoints', 'disqualifiedPoints'),
}


def _read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def _publish(folder, stem, value):
    folder.mkdir(parents=True, exist_ok=True)
    temp = folder / f'{stem}-{uuid4().hex}.tmp'
    temp.write_text(json.dumps(value, indent=2, allow_nan=False), encoding='utf-8')
    os.replace(temp, folder / f'{stem}.json')


def _lock(root, context):
    year, round_number = context['year'], context['round']
    schedule = archive_root(root) / 'schedules' / f'{year}.json'
    sessions = official_weekends(_read(schedule))[(year, round_number)]
    session = fantasy_lock_session(year, [row for row in sessions if row['MeetingName'] == context['event']])
    start = instant(session['SessionStartDateISO8601']) if session else None
    if not start:
        raise ValueError('The official Fantasy lock could not be established.')
    return start


def _quote(root, year, round_number, until):
    archive = archive_root(root)
    manifests = [_read(p) for p in (archive / 'captures').glob(f'*official_{year}_{round_number}_*/manifest.json')]
    candidates = sorted((m for m in manifests if instant(m['captured_at']) <= until),
                        key=lambda m: instant(m['captured_at']), reverse=True)
    for manifest in candidates:
        rows = [r for r in _capture_rows(archive, manifest)
                if r['is_active'].lower() in {'true', '1'} and r['points_status'] == 'unavailable']
        if rows and len({r['code'] for r in rows}) == len(rows):
            return rows, manifest['captured_at']
    return [], None


def _capture(root, runtime, folder, manifest, lock, diagnostic):
    context = manifest['context']
    if digest(runtime / 'src/fantasy.py') != manifest['model_source_hashes'].get('fantasy.py'):
        raise ValueError('Fantasy scoring source differs from the frozen forecast.')
    features, options, input_origin = simulation_inputs(runtime, folder, manifest)
    if (not features['grid_source'].eq('estimated_model_grid').all() or options.get('sample_estimated_grid')
            or options.get('agent_settings')):
        raise ValueError('The forecast is outside the fixed estimated grid comparison.')
    config = _read(folder / 'frozen/forecast_config.json')
    if config['model'].get('sprint_model', 'off') != 'off':
        raise ValueError('The shadow supports non-sprint forecasts only.')
    ctor_path = folder / 'source/fantasy_constructor_summary.csv'
    pit_points = pd.read_csv(ctor_path).set_index('Team')['pit_stop_points'].to_dict()
    quote, quoted_at = _quote(root, context['year'], context['round'], min(utc_now(), lock))
    rule = fantasy_scoring_for_season(context['year'])
    seed = int(config['run']['random_seed'])
    runs = {}
    forecast_columns = ['Driver', 'avg_fantasy_points', 'avg_quali_points', *COMPONENTS]
    for arm in ARMS:
        summary, _, races = simulate_races(features, n_sims=SIMULATIONS, seed=seed,
                                          **{**options, 'sample_estimated_grid': arm == 'sampled_grid'})
        prices = folder / 'frozen/fantasy_market_prices.csv'
        drivers, scored = calculate_fantasy_summary(races, summary, prices_path=str(prices), scoring=rule)
        constructors = constructor_fantasy_summary(scored, rule, pit_points)
        runs[arm] = {
            'drivers': drivers[forecast_columns].to_dict('records'),
            'constructors': constructors[['Team', 'avg_constructor_points']].to_dict('records'),
            'team': None,
        }
        if quote:
            pool, teams, missing = market_assets(quote, drivers, constructors)
            if not missing and len(pool) == len(drivers) and len(teams) == len(constructors):
                team, = pick_teams(pool, teams, budget=100, boost=True, top=1)
                runs[arm]['team'] = {'assets': [a['code'] for a in team['drivers'] + team['constructors']],
                                     'boost': team['boost']}
            else:
                runs[arm]['team_unavailable'] = {'missing_market_assets': missing}
    finished = utc_now()
    if not diagnostic and finished >= lock:
        raise ValueError('The paired shadow finished after team lock.')
    return {
        'version': 1, 'category': 'retrospective' if diagnostic else 'prospective',
        'context': context, 'source_job': folder.name, 'lock_utc': lock.isoformat(),
        'captured_at_utc': finished.isoformat(), 'input_origin': input_origin,
        'source_manifest_sha256': digest(folder/'frozen/manifest.json'),
        'constructor_source_sha256': digest(ctor_path), 'analysis_sha256': digest(Path(__file__)),
        'grid_sampler_sha256': digest(runtime/'src/grid_penalties.py'), 'simulations_per_arm': SIMULATIONS, 'seed': seed,
        'quote_captured_at': quoted_at, 'quote_asset_ids': {r['code']: r['asset_id'] for r in quote},
        'arms': runs,
    }


def _components(payload, round_number, actual):
    round_data = (payload or {}).get('seasonResult', {}).get('raceResults', {}).get(str(round_number), {})
    joined = {}
    for row in round_data.get('drivers', []):
        code = row['abbreviation']
        race = (row.get('raceResult') or {}).get('R', {})
        if code not in actual or number(race.get('totalPoints', {}).get('points')) != actual[code]['race_points']:
            continue
        observed = {}
        for name, keys in COMPONENTS.items():
            values = [number(race.get(key, {}).get('points')) for key in keys]
            if all(value is not None for value in values):
                observed[name] = sum(values)
        joined[code] = observed
    return joined


def _metric(predicted, actual):
    error = (predicted - actual).dropna()
    return {'count': int(len(error)), 'mae': round(float(error.abs().mean()), 4),
            'bias': round(float(error.mean()), 4)} if len(error) else None


def _score(drivers, actual, components):
    frame = pd.DataFrame(drivers).set_index('Driver')
    official = pd.DataFrame.from_dict(actual, orient='index')
    if official.empty or not set(frame.index).issubset(official.index):
        return None
    official = official.loc[frame.index].apply(pd.to_numeric, errors='coerce')
    if official.actual_points.isna().any():
        return None
    rho = number(frame.avg_fantasy_points.corr(official.actual_points, method='spearman'))
    boost = frame.avg_fantasy_points.idxmax()
    result = {
        'total': _metric(frame.avg_fantasy_points, official.actual_points),
        'qualifying': _metric(frame.avg_quali_points, official.qualifying_points),
        'race': _metric(frame.avg_fantasy_points - frame.avg_quali_points, official.race_points),
        'spearman': round(rho, 4) if rho is not None else None,
        'top_projected_driver': boost, 'top_projected_driver_actual': float(official.loc[boost, 'actual_points']),
        'best_actual_driver_points': float(official.actual_points.max()),
    }
    for name in COMPONENTS:
        if name in frame:
            observed = pd.Series({code: row.get(name) for code, row in components.items()}, dtype=float)
            result[name] = _metric(frame[name], observed)
    return result


def _actual(rows, context):
    season, round_number = str(context['year']), str(context['round'])
    return [r for r in rows if (r['source'], r['season'], r['round'], r['points_status'])
            == ('official', season, round_number, 'completed')]


def _report(root, out, runs):
    rows, _, _ = history(root)
    tools = {}
    published, paired = [], []
    for folder, manifest in runs:
        context = manifest['context']
        actual = _actual(rows, context)
        if not actual:
            continue
        fields = ('actual_points', 'qualifying_points', 'race_points')
        drivers = {r['code']: {k: number(r[k]) for k in fields} for r in actual
                   if r['asset_type'] == 'driver' and r['is_active'].lower() in {'true', '1'}}
        actual_by_id = {r['asset_id']: number(r['actual_points']) for r in actual}
        year = context['year']
        if year not in tools:
            tools[year] = latest_tools_payload(root, year)
        components = _components(tools[year], context['round'], drivers)
        frozen = pd.read_csv(folder/'frozen/simulation_summary.csv')
        clean = frozen.astype(object).where(pd.notna(frozen), None).to_dict('records')
        published.append({'context': context, 'job': folder.name, 'metrics': _score(clean, drivers, components)})
        for category in ('retrospective', 'prospective'):
            path = out/category/f'{folder.name}.json'
            if not path.is_file():
                continue
            capture = _read(path)
            scores = {}
            for arm, record in capture['arms'].items():
                metrics = _score(record['drivers'], drivers, components)
                team = record['team']
                if metrics is not None and team:
                    points = {code: actual_by_id.get(capture['quote_asset_ids'][code]) for code in team['assets']}
                    if all(value is not None for value in points.values()):
                        metrics['team_actual_points'] = sum(points.values()) + points[team['boost']]
                scores[arm] = metrics
            paired.append({'context': context, 'category': category, 'job': folder.name, 'scores': scores})
    return {'published_fp3': published, 'shadow_comparisons': paired,
            'notes': ['Official Fantasy archive supplies completed totals.',
                      'Fantasy Tools supplies component points only when the race total matches the official total.',
                      'Shadow teams use $100m, 2x boost and zero transfer costs. Score held plans in Race Workbench.']}


def run(root, runtime, diagnostic=False):
    out = root/'outputs/fp3_fantasy_shadow'
    now = utc_now()
    category = 'retrospective' if diagnostic else 'prospective'
    runs, statuses = [], []
    failed = False
    for forecast in forecast_feed(root, str(root))['runs']:
        if forecast['context']['session'] != 'FP3' or forecast['category'] != 'prospective':
            continue
        folder = Path(forecast['id'])
        manifest = verified_snapshot(folder)
        context = manifest['context']
        runs.append((folder, manifest))
        lock = None
        try:
            lock = _lock(root, context)
            if instant(manifest['created_at_utc']) >= lock or (not diagnostic and now >= lock):
                continue
            if (out/category/f'{folder.name}.json').is_file():
                continue
            record = _capture(root, runtime, folder, manifest, lock, diagnostic)
            _publish(out/category, folder.name, record)
            statuses.append({'job': folder.name, 'status': 'captured'})
        except (KeyError, OSError, ValueError) as exc:
            statuses.append({'job': folder.name, 'status': 'skipped', 'reason': str(exc)})
            failed |= not diagnostic and lock is not None and now < lock
    report = _report(root, out, runs)
    print(json.dumps({'captures': statuses, 'published_scored': len(report['published_fp3']),
                      'paired_scored': len(report['shadow_comparisons'])}))
    _publish(out, 'latest_review', {**report, 'checked_at_utc': utc_now().isoformat(), 'captures': statuses})
    return int(failed)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, required=True)
    parser.add_argument('--diagnostic', action='store_true', help='Replay inspected historical evidence.')
    args = parser.parse_args()
    raise SystemExit(run(args.workspace.resolve(), Path.cwd(), args.diagnostic))
