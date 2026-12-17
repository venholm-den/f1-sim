"""Replay pre-lock Fantasy policies and short/long-run ablations, with no account access."""
from __future__ import annotations

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from scripts.prelock_fantasy_backtest import (
    SOURCE, active, actual_points, capture, capture_index, evaluate, key, read, timestamp,
)
from scripts.practice_grid_trial import _design, short_runs
from src.app_services.beta import digest, verified_snapshot
from src.app_services.prediction_trials import simulation_inputs
from src.fantasy import add_constructor_fantasy_points, calculate_fantasy_summary
from src.fantasy_market import archive_root, expected_pit_stop_points, latest_tools_payload, number
from src.fantasy_season_policy import State, advance, decide
from src.fantasy_team import market_assets
from src.features import _prepare_laps
from src.grid_penalties import sample_grids
from src.long_run_pace import estimate_long_run_pace
from src.model_config import fantasy_scoring_for_season
from src.simulate import simulate_races

ARMS = {'form_only': (False, False), 'short_only': (True, False),
        'long_only': (False, True), 'short_and_long': (True, True)}
CATEGORIES = ['finish_fantasy_points', 'quali_fantasy_points', 'position_change_points',
              'overtake_points', 'fastest_lap_points', 'dnf_penalty_points']


def projected_chips(scored, constructors, teams):
    driver_matrix = scored.pivot(index='sim_id', columns='Driver', values='fantasy_points')
    if driver_matrix.isna().any().any():
        raise ValueError('Driver simulation draws are incomplete.')
    draws = {c: driver_matrix[c].to_numpy(float) for c in driver_matrix}
    positive = scored[CATEGORIES + ['dotd_points']].clip(lower=0).sum(axis=1)
    clipped = positive.groupby(scored.Driver).mean().to_dict()
    # The official breakdown has one column per constructor scoring category.
    joint = scored.groupby(['sim_id', 'Team'])[CATEGORIES].sum().clip(lower=0).sum(axis=1)
    indexed = constructors.set_index(['sim_id', 'Team'])
    joint = joint + indexed['teamwork_points'].clip(lower=0) + indexed['pit_stop_points'].clip(lower=0)
    if joint.isna().any():
        raise ValueError('Constructor scoring categories do not align.')
    by_team = joint.groupby(level='Team').mean()
    clipped.update({a['code']: float(by_team[a['team']]) for a in teams})
    return draws, clipped


def actual_no_negative(payload, round_number, official):
    result = {}
    if not payload:
        return result
    for side in ('drivers', 'constructors'):
        for row in payload['seasonResult']['raceResults'].get(str(round_number), {}).get(side, []):
            sessions = row.get('raceResult') or {}
            totals = [((sessions.get(k) or {}).get('totalPoints') or {}) for k in ('Q', 'R')]
            ordinary = [number(x.get('points')) for x in totals]
            no_negative = [number(x.get('nnPoints')) for x in totals]
            code = row['abbreviation']
            if None not in ordinary + no_negative and sum(ordinary) == official.get(code):
                result[code] = sum(no_negative)
    return result


def realised(decision, actual, nn):
    ds, cs = decision['drivers'], decision['constructors']
    chip = decision['chip']
    if chip == 'no_negative' and not set(ds + cs) <= nn.keys():
        return None
    scores = nn if chip == 'no_negative' else actual
    regular = max(scores[c] for c in ds) if chip == 'autopilot' else scores[decision['boost']]
    extra = 2 * scores[decision['triple']] if chip == 'triple_boost' else 0
    return sum(scores[c] for c in ds + cs) + regular + extra + decision['penalty']


def study(root, packet_path, index, n_sims):
    # Reuse the historical benchmark's full time, source, market and roster checks.
    verified = evaluate(root, packet_path, index)
    packet = read(packet_path)
    context = packet['context']
    year, rnd, stage = context['year'], context['round'], context['session']
    folder = root / 'outputs/app_runs' / packet_path.stem
    source = verified_snapshot(folder)
    features, options, _ = simulation_inputs(root, folder, source)
    if not features.grid_source.eq('estimated_model_grid').all() or options.get('agent_settings'):
        raise ValueError('This test requires the aggregate estimated-grid engine.')
    practice_key = f'{year}_{rnd:02}_{stage}'
    practice_folder, = [p.parent for p in (root / 'outputs/practice_collection' / practice_key).glob('*/manifest.json')
                        if digest(p) == packet['practice_manifest_sha256']]
    evidence = read(practice_folder / 'collection.json')
    eligible = {r['session'] for r in evidence['sessions']
                if r['status'] == 'completed' and r['eligible_pre_qualifying']}
    laps = pd.read_csv(practice_folder / 'laps.csv', low_memory=False)
    laps = {code: part for code, part in laps[laps.Session.isin(eligible)].groupby('Session')}
    fit = read(root / 'outputs/practice_grid_trial' / f'{year}_archive_fit.json')
    params = fit['models'][stage]
    design = _design(features[['Driver', 'Team']], pd.DataFrame(fit['prior']),
                     {code: short_runs(frame) for code, frame in laps.items()}, stage)
    lineup_prior = design['prior'].to_numpy()
    short_prediction = np.clip(params['intercept'] + design[params['columns']].to_numpy() @ params['coef'], 0, 1)

    # Incremental race-only perturbation: compare sustained stints at the
    # latest session with useful coverage. No long-run evidence enters Q.
    long = {}
    for code in ('FP3', 'FP2', 'FP1'):
        if code not in laps:
            continue
        prepared = _prepare_laps(laps[code])
        runs = estimate_long_run_pace(prepared[prepared['TruePaceEligible']])
        if len(runs) >= 4:
            center = runs.long_run_relative_pace.median()
            long = {r.Driver: float(np.clip(r.long_run_relative_pace - center, -.5, .5)
                                   * r.long_run_confidence * .25) for r in runs.itertuples()}
            break
    archive = archive_root(root)
    def archived(ref, status):
        rows, _ = capture(archive, (r for r in index[rnd] if r[1].parent.name == ref['capture']),
                          status=status, year=year, round_number=rnd, event=context['event'])
        return rows
    quote = [r for r in archived(verified['quote'], 'unavailable') if active(r)]
    observed = actual_points(archived(verified['actual'], 'completed'))
    actual = {r['code']: observed[key(r)] for r in quote}
    cutoff = context['data_cutoff_utc']
    payload = latest_tools_payload(root, year, as_of=cutoff)
    pit = expected_pit_stop_points(payload, year, dict(zip(features.Driver, features.Team)),
                                   before_round=rnd) if payload else {}
    rules = fantasy_scoring_for_season(year)
    nn = actual_no_negative(latest_tools_payload(root, year), rnd, actual)
    with open(archive / 'schedules' / f'{year}.json', encoding='utf-8') as stream:
        from src.fantasy_market import official_weekends
        remaining = sum(y == year and r >= rnd for y, r in official_weekends(json.load(stream)))
    results = {}
    for name, (short_enabled, long_enabled) in ARMS.items():
        frame = features.copy()
        frame['qualifying_position'] = 1 + (len(frame) - 1) * (short_prediction if short_enabled else lineup_prior)
        if long_enabled:
            delta = frame.Driver.map(long).fillna(0.0)
            frame['race_pace_score'] += delta
            # Preserve the engine's relative long-stint penalty while updating race pace.
            frame['long_run_pace_score'] += delta

        def sampler(qualifying, places, back, n_sims, seed):
            return sample_grids(qualifying, places, back, n_sims, seed,
                                spread_positions=max(.5, params['residual_sd'] * (len(frame) - 1)))

        with patch('src.grid_penalties.sample_grids', sampler):
            summary, _, raw = simulate_races(frame, n_sims=n_sims, seed=packet['seed'],
                                             **{**options, 'sample_estimated_grid': True})
        summary, scored = calculate_fantasy_summary(raw, summary,
            prices_path=str(folder / 'frozen/fantasy_market_prices.csv'), scoring=rules)
        constructors = add_constructor_fantasy_points(scored, rules, pit)
        team_summary = (constructors.groupby('Team', as_index=False).constructor_fantasy_points.mean()
                        .rename(columns={'constructor_fantasy_points': 'avg_constructor_points'}))
        drivers, teams, missing = market_assets(quote, summary, team_summary)
        if missing or {a['code'] for a in drivers + teams} != set(actual):
            raise ValueError('The draft has incomplete verified market coverage.')
        draws, clipped = projected_chips(scored, constructors, teams)
        # A standalone archived race cannot establish a particular held team or
        # which chips survived earlier rounds. Replay it as a fresh entry.
        base = decide(drivers, teams, State(), rounds_left=remaining, allow_chips=False)
        auto = decide(drivers, teams, State(), rounds_left=remaining, draws=draws, clipped=clipped)
        state_after = asdict(advance(State(), auto))
        state_after['used'] = sorted(state_after['used'])
        results[name] = {'without_chip': {**base, 'actual': realised(base, actual, nn)},
                         'autonomous_draft': {**auto, 'actual': realised(auto, actual, nn)},
                         'state_after': state_after}
    return {'round': rnd, 'stage': stage, 'job': packet_path.stem, 'matched_long_run_drivers': len(long),
            'sims_per_arm': n_sims, 'lock': verified['lock'], 'evaluation': results}


def run(root, output, year, n_sims):
    index = capture_index(archive_root(root), year)
    rows, skipped = [], []
    for packet in sorted((root / SOURCE).glob('*.json')):
        try:
            if read(packet)['context']['year'] == year:
                rows.append(study(root, packet, index, n_sims))
        except (KeyError, OSError, TypeError, ValueError) as exc:
            skipped.append({'packet': packet.stem, 'reason': str(exc)})
    output.mkdir(parents=True, exist_ok=False)
    report = {'mode': 'retrospective diagnostic; standalone fresh drafts, not a complete season replay',
              'races': len({r['round'] for r in rows}), 'records': rows, 'skipped': skipped}
    (output / 'report.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    for row in rows:
        print(row['round'], row['stage'], [(k, v['without_chip']['actual'], v['autonomous_draft']['chip'],
              v['autonomous_draft']['actual']) for k, v in row['evaluation'].items()])
    print(json.dumps({'output': str(output), 'races': report['races'], 'skipped': skipped}))
    return 0 if rows else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--year', type=int, default=2026)
    parser.add_argument('--simulations', type=int, default=1200)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if not 100 <= args.simulations <= 5000:
        parser.error('Use between 100 and 5000 simulations per arm.')
    root = Path.cwd()
    output = args.output or root / 'outputs/fantasy_season_policy' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    raise SystemExit(run(root, output, args.year, args.simulations))
