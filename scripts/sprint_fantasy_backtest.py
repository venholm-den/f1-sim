"""Replay FP1 vs Sprint Qualifying grid updates on archived Sprint weekends."""
from __future__ import annotations

import argparse
from collections import defaultdict
from contextlib import nullcontext
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import fastf1
from fastf1.exceptions import DataNotLoadedError
import numpy as np
import pandas as pd

from main import _build_baseline_features
from scripts.fp3_fantasy_shadow import _lock
from scripts.prelock_fantasy_backtest import FINAL_DECISION_LEAD, active, capture, capture_index
from src.app_services.beta import completed_session_data, digest, dump_new
from src.app_services.fantasy_decisions import FREE, KEEP, PAID_ALLOWED, review_lineups, transfer_comparison
from src.collect import _load_fastf1_session
from src.data_sources.fastf1_cache import enable_cache
from src.fantasy import (add_constructor_fantasy_points, add_simulated_fantasy_points,
                         summarize_constructor_fantasy_points)
from src.fantasy_draws import compare_with_keep, save_fantasy_draws
from src.fantasy_market import (archive_root, expected_pit_stop_points, instant, latest_tools_payload, number,
                                official_weekends, parse_tools)
from src.fantasy_team import market_assets, pick_teams, team_key
from src.features import build_driver_features
from src.forecast_roster import session_roster, validate_roster
from src.grid import build_grid_features
from src.model import build_model_features
from src.model_config import fantasy_scoring_for_season
from src.performance import add_performance_profile
from src.reliability import apply_reliability_profile, infer_reliability_profile, load_team_power_units
from src.simulate import simulate_races
from src.sprint import add_sprints, load_sprint_qualifying_session, simulate_sprints, sprint_qualifying_grid
from src.track import load_track_profile
from src.venues import venue_for_context
from src.weather import summarize_weather

CONSTRUCTOR_CODES = {
    'alpine': 'ALP', 'astonmartin': 'AST', 'audi': 'AUD', 'cadillac': 'CAD', 'ferrari': 'FER',
    'haas': 'HAA', 'kicksauber': 'KCK', 'mclaren': 'MCL', 'mercedes': 'MER', 'rb': 'VRB',
    'racingbulls': 'VRB', 'redbullracing': 'RED', 'williams': 'WIL',
}
OFFICIAL_CONSTRUCTOR_ALIASES = {'RBR': 'RED', 'RBS': 'VRB'}


def market_code(row):
    code = row['code']
    return OFFICIAL_CONSTRUCTOR_ALIASES.get(code, code) if row['asset_type'] == 'constructor' else code


def read_market(workspace, year):
    archive = archive_root(workspace)
    manifest = json.loads((archive / 'index.json').read_text())['captures'][f'tools_{year}']
    payload = latest_tools_payload(workspace, year)
    rows = parse_tools(payload, year, manifest['captured_at'], manifest['source_url'])
    by_round = defaultdict(list)
    for row in rows:
        by_round[row['round']].append(row)
    return payload, by_round, {key: manifest[key] for key in ('source_url', 'raw_sha256', 'captured_at')}


def validate_round_prices(workspace, market):
    """Cross-check source-reported prices and scores against independent captures."""
    archive = archive_root(workspace)
    year = 2026
    schedule = json.loads((archive / 'schedules/2026.json').read_text())
    official_index = capture_index(archive, year)
    checks = []
    for (_, rnd), weekend in sorted(official_weekends(schedule).items()):
        if rnd not in official_index or rnd not in market:
            continue
        event = next(row['MeetingName'] for row in weekend if row['SessionType'] == 'Race')
        try:
            lock = _lock(workspace, {'year': year, 'round': rnd, 'event': event})
        except ValueError:
            lock = None
        reported = {(r['asset_type'], market_code(r)): r for r in market[rnd]
                    if r['asset_type'] == 'constructor' or active(r)}
        for status in ('unavailable', 'completed'):
            candidates = [entry for entry in official_index[rnd]
                          if status == 'completed' or (lock and entry[0] < lock)]
            try:
                rows, source = capture(archive, candidates, status=status, year=year,
                                       round_number=rnd, event=event)
            except ValueError:
                continue
            joined = [(r, reported.get((r['asset_type'], market_code(r)))) for r in rows if active(r)]
            field = 'price' if status == 'unavailable' else 'actual_points'
            matches = sum(other is not None and number(r[field]) == number(other[field]) for r, other in joined)
            checks.append({'round': rnd, 'event': event, 'field': field, 'matched': matches, 'assets': len(joined),
                           'captured_at': source['captured_at']})
    return checks


def eligible_market(fp1, round_rows):
    roster = fp1.results[['Abbreviation', 'TeamName']].dropna().drop_duplicates()
    roster = roster[roster.Abbreviation.isin(session_roster(fp1))]
    if roster.Abbreviation.duplicated().any() or set(roster.Abbreviation) != set(session_roster(fp1)):
        raise ValueError('FP1 team or driver identity is incomplete.')
    names = {name: CONSTRUCTOR_CODES.get(team_key(name)) for name in roster.TeamName.unique()}
    if None in names.values() or len(set(names.values())) != len(names):
        raise ValueError('FP1 constructor names are missing or ambiguous.')
    team_by_driver = dict(zip(roster.Abbreviation, roster.TeamName.map(names)))
    names = {code: name for name, code in names.items()}
    selected = [
        {**row, 'name': names[row['code']]} if row['asset_type'] == 'constructor' else row
        for row in round_rows
        if (row['code'] in names if row['asset_type'] == 'constructor'
            else row['code'] in team_by_driver and row['team'] == team_by_driver[row['code']])
    ]
    expected = set(names) | set(team_by_driver)
    if {row['code'] for row in selected} != expected or len(selected) != len(expected):
        raise ValueError('The FP1 roster does not match one historical Fantasy asset per driver and constructor.')
    if any((number(row['price']) or 0) <= 0 or row['points_status'] != 'completed'
           or number(row['actual_points']) is None for row in selected):
        raise ValueError('Prices or final Fantasy points are incomplete for the FP1 roster.')
    return selected


def starting_team(quote, previous_rows, rules):
    """Build one shared $100m team from the previous three completed rounds."""
    previous = defaultdict(list)
    for row in previous_rows:
        points = number(row['actual_points'])
        if row['points_status'] == 'completed' and points is not None:
            previous[(row['asset_type'], row['asset_id'])].append(points)
    if not previous:
        raise ValueError('No earlier same-season Fantasy results for the held-team policy.')
    priced = {'driver': [], 'constructor': []}
    for row in quote:
        scored = previous.get((row['asset_type'], row['asset_id']), [])
        priced[row['asset_type']].append({'code': row['code'], 'team': row['name'], 'price': row['price'],
                                          'points': float(np.mean(scored)) if scored else 0.0})
    team, = pick_teams(priced['driver'], priced['constructor'], rules=rules, top=1)
    return {'current': [member['code'] for member in team['drivers'] + team['constructors']],
            'bank': team['budget_left'], 'held_boost': team['boost'],
            'boost': True, 'budget': None, 'include': [], 'exclude': []}


def fp1_inputs(fp1, metadata, history, power_units, workspace):
    baseline = _build_baseline_features(history)
    practice = build_driver_features(fp1.laps)
    if baseline.empty or practice.empty:
        raise ValueError('FP1 or earlier race features are missing.')
    features = validate_roster(build_model_features(practice, baseline, 'FP1'), session_roster(fp1))
    features = build_grid_features(features, practice, 'FP1', current_session=fp1)
    reliability = infer_reliability_profile(recent_races=history, team_power_units=power_units)
    features = apply_reliability_profile(features, reliability)
    features = add_performance_profile(features, practice, baseline, 'FP1', metadata)
    track = load_track_profile(metadata['event'], path=str(workspace / 'data/track_profiles.csv'), metadata=metadata)
    options = {'overtaking_difficulty': float(track['overtaking_difficulty']),
               'weather_modifiers': summarize_weather(fp1, track_profile=track, use_forecast=False)}
    return features, options


def evaluate_event(workspace, fp1, metadata, history, sq_grid, lock, quote, previous_rows, tools, power_units,
                   n_sims, seed, *, draw_directory=None):
    year, rnd = metadata['year'], metadata['round']
    cutoff = lock - FINAL_DECISION_LEAD
    positions, sq_end = sq_grid
    features, options = fp1_inputs(fp1, metadata, history, power_units, workspace)
    scoring = fantasy_scoring_for_season(year)
    rules = scoring['team']
    plan = starting_team(quote, previous_rows, rules)
    actual = {row['code']: row['actual_points'] for row in quote}
    actual_sprint = {row['code']: row['sprint_points'] for row in quote}
    pit_points = expected_pit_stop_points(tools, year, dict(zip(features.Driver, features.Team)), before_round=rnd)
    _, _, raw = simulate_races(features, n_sims, seed, **options)
    projections = {}
    sprint_mae = {}
    draw_files = {}
    for stage, grid in [('FP1', None), ('SQ', positions)]:
        sprints = simulate_sprints(features, n_sims, seed, sprint_grid=grid, **options,
                                   lap_length_metres=metadata['venue'].get('lap_length_metres'))
        fantasy = add_simulated_fantasy_points(add_sprints(raw, sprints), scoring)
        summary = fantasy.groupby(['Driver', 'Team'], as_index=False).agg(
            avg_fantasy_points=('fantasy_points', 'mean'),
            avg_sprint_fantasy_points=('sprint_fantasy_points', 'mean'))
        summary = summary.sort_values('avg_fantasy_points', ascending=False, kind='stable')
        team_draws = add_constructor_fantasy_points(fantasy, scoring, pit_points)
        teams = summarize_constructor_fantasy_points(team_draws)
        drivers, constructors, missing = market_assets(quote, summary, teams)
        codes = [a['code'] for a in drivers + constructors]
        if missing or len(codes) != len(actual) or set(codes) != set(actual):
            raise ValueError('The projected and archived Fantasy markets differ.')
        projections[stage] = {'drivers': drivers, 'constructors': constructors}
        if draw_directory is not None:
            path = Path(draw_directory) / f'{stage}.npz'
            save_fantasy_draws(path, fantasy, team_draws)
            draw_files[stage] = (path, digest(path))
        errors = [abs(row.avg_sprint_fantasy_points - actual_sprint[row.Driver])
                  for row in summary.itertuples() if actual_sprint[row.Driver] is not None]
        sprint_mae[stage] = round(float(np.mean(errors)), 3) if len(errors) == len(drivers) else None
    lineups = []
    for free_transfers in range(4):
        for stage in ('FP1', 'SQ'):
            picks, multiplier = transfer_comparison(
                projections, {**plan, 'free_transfers': free_transfers}, stage, rules=rules)
            scores = review_lineups(picks, actual, multiplier)
            chances = {}
            if free_transfers == rules['free_transfers'] and stage in draw_files:
                paired = compare_with_keep(*draw_files[stage], projections[stage], picks, multiplier, n_sims=n_sims)
                if paired is None:
                    raise ValueError('Paired Fantasy draws do not reproduce the forecast.')
                chances = paired['win_chances']
            for choice in (KEEP, FREE, PAID_ALLOWED):
                lineup, metrics = picks[choice], scores[choice]
                lineups.append({'stage': stage, 'policy': choice, 'free_transfers': free_transfers,
                                'assets': lineup['assets'], 'boost': lineup['boost'], 'cost': lineup['cost'],
                                'transfers': len(lineup['transfers_in']), 'projected': lineup['projected'][stage],
                                **metrics, **({'win_chance': chances[choice]} if choice in chances else {})})
    return {'lock': lock.isoformat(), 'decision_cutoff': cutoff.isoformat(), 'sq_completed_at': sq_end,
            'baseline_races': [context for _, context in history], 'held_team': plan,
            'fp1_grid': dict(zip(features.Driver, features.grid_position)), 'sq_grid': positions,
            'driver_sprint_points_mae': sprint_mae, 'lineups': lineups}


def pairs(weekends):
    rows = []
    for weekend in weekends:
        lookup = {(row['stage'], row['policy'], row['free_transfers']): row for row in weekend['lineups']}
        for policy in (FREE, PAID_ALLOWED):
            for free in range(4):
                fp1, sq = (lookup[stage, policy, free] for stage in ('FP1', 'SQ'))
                rows.append({**{k: weekend[k] for k in ('year', 'round', 'event')},
                             'policy': policy, 'free_transfers': free,
                             'fp1_net': fp1['points'], 'sq_net': sq['points'],
                             'sq_minus_fp1': sq['points'] - fp1['points'],
                             'fp1_transfer_penalty': fp1['transfer_penalty'],
                             'sq_transfer_penalty': sq['transfer_penalty'],
                             'sq_penalty_delta': sq['transfer_penalty'] - fp1['transfer_penalty'],
                             'fp1_gain_vs_keep': fp1['gain'], 'sq_gain_vs_keep': sq['gain'],
                             'changed_assets': set(fp1['assets']) != set(sq['assets']),
                             'changed_boost': fp1['boost'] != sq['boost']})
    return pd.DataFrame(rows)


def summarize(frame):
    if frame.empty:
        return []
    rng = np.random.default_rng(20261211)
    rows = []
    for (policy, free), group in frame.groupby(['policy', 'free_transfers']):
        values = group.sq_minus_fp1.to_numpy()
        draws = rng.choice(values, size=(10_000, len(values)), replace=True).mean(axis=1)
        rows.append({'policy': policy, 'free_transfers': int(free), 'weekends': len(values),
                     'mean_sq_minus_fp1': round(float(values.mean()), 3),
                     'total_sq_minus_fp1': float(values.sum()),
                     'wins': int((values > 0).sum()), 'ties': int((values == 0).sum()),
                     'losses': int((values < 0).sum()),
                     'mean_bootstrap_interval': [round(float(x), 3) for x in np.quantile(draws, [.025, .975])],
                     'mean_fp1_vs_keep': round(float(group.fp1_gain_vs_keep.mean()), 3),
                     'mean_sq_vs_keep': round(float(group.sq_gain_vs_keep.mean()), 3),
                     'total_sq_penalty_delta': float(group.sq_penalty_delta.sum())})
    return rows


def run(workspace, output, years, n_sims, seed, *, keep_chances=False):
    enable_cache(workspace / 'data/cache')
    fastf1.Cache.offline_mode(True)
    fastf1.set_log_level('ERROR')
    power_units = load_team_power_units(str(workspace / 'data/team_power_units.csv'))
    history = []
    weekends, skipped, sources = [], [], {}
    checks = []
    for year in range(min(years) - 1, max(years) + 1):
        schedule = fastf1.get_event_schedule(year)
        if year in years:
            tools, market, sources[year] = read_market(workspace, year)
            sprint_dates = {int(r['roundNumber']): instant(r['start_times'].get('sprint'))
                            for r in tools['races'] if r['sprint']}
            if year == 2026:
                checks = validate_round_prices(workspace, market)
        for _, event in schedule[schedule.RoundNumber.gt(0)].sort_values('RoundNumber').iterrows():
            rnd = int(event.RoundNumber)
            if year in years and 'sprint' in event.EventFormat.lower():
                metadata = {'year': year, 'round': rnd, 'event': str(event.EventName), 'session': 'FP1'}
                try:
                    lock = sprint_dates.get(rnd)
                    calendar_lock = next((instant(event[f'Session{i}DateUtc']) for i in range(1, 6)
                                          if event.get(f'Session{i}') == 'Sprint'), None)
                    if not lock or lock != calendar_lock:
                        raise ValueError('Archive and calendar do not agree on the Sprint start.')
                    fp1 = _load_fastf1_session(year, rnd, 'FP1')
                    if completed_session_data(fp1) is not True:
                        raise ValueError('FP1 completion could not be confirmed.')
                    sq = load_sprint_qualifying_session(year, rnd)
                    sq_grid = sprint_qualifying_grid(sq, session_roster(fp1), lock - FINAL_DECISION_LEAD)
                    archive_races = {int(row['roundNumber']): instant(row['start_times']['race'])
                                     for row in tools['races']}
                    prior = [row for previous in range(max(rnd - 3, 1), rnd)
                             if previous in archive_races and archive_races[previous] < lock - FINAL_DECISION_LEAD
                             for row in market[previous]]
                    recent = []
                    for historic_year, historic_round in reversed(history[-2:]):
                        race = _load_fastf1_session(historic_year, historic_round, 'R')
                        # Missing outcome labels do not disqualify valid prior clean laps.
                        # The reliability helper excludes unknown statuses from its denominator.
                        if race.laps.empty or 'Driver' not in race.laps:
                            raise ValueError('Earlier Grand Prix lap history is incomplete.')
                        recent.append((race, {'year': historic_year, 'round': historic_round,
                                              'event': str(race.event['EventName']), 'session': 'R'}))
                    quote = eligible_market(fp1, market[rnd])
                    metadata['venue'] = venue_for_context(metadata, session=fp1)
                    with (TemporaryDirectory() if keep_chances else nullcontext()) as draw_directory:
                        record = evaluate_event(workspace, fp1, metadata, recent, sq_grid, lock, quote, prior, tools,
                                                power_units, n_sims, seed, draw_directory=draw_directory)
                    weekends.append({**{k: metadata[k] for k in ('year', 'round', 'event')}, **record})
                    print(f'{year} {metadata["event"]}: paired', flush=True)
                except (ValueError, KeyError, OSError, DataNotLoadedError) as exc:
                    skipped.append({**metadata, 'reason': str(exc)})
                    print(f'{year} {metadata["event"]}: {exc}', flush=True)
            history.append((year, rnd))
    table = pairs(weekends)
    report = {'method': 'retrospective_grid_only', 'years': sorted(years), 'simulations_per_arm': n_sims, 'seed': seed,
              'market_evidence': 'Source-reported round prices and completed Fantasy points',
              'hold_policy': 'New $100m starting lineup from up to three preceding same-season Fantasy results',
              'timing': 'FastF1 terminal SQ timestamp checked 15 minutes before archived Sprint start',
              'keep_chances': keep_chances,
              'sources': sources, 'price_and_score_checks': checks, 'summary': summarize(table),
              'weekends': weekends, 'skipped': skipped, 'script_sha256': digest(__file__)}
    dump_new(output / 'report.json', report)
    table.to_csv(output / 'paired_points.csv', index=False)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, default=Path.cwd())
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--years', type=int, nargs='+', default=[2024, 2025, 2026])
    parser.add_argument('--n-sims', type=int, default=10_000)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--keep-chances', action='store_true',
                        help='Compare each lineup with Keep on shared simulations at the default transfer allowance.')
    args = parser.parse_args()
    if not 100 <= args.n_sims <= 100_000:
        parser.error('--n-sims must be between 100 and 100,000')
    args.output.mkdir(parents=True)
    report = run(args.workspace.resolve(), args.output, set(args.years), args.n_sims, args.seed,
                 keep_chances=args.keep_chances)
    print(f'{len(report["weekends"])} paired weekends, {len(report["skipped"])} skipped. {args.output / "report.json"}')


if __name__ == '__main__':
    main()
