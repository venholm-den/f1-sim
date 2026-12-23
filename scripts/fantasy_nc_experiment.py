"""Compare a Fantasy-only race non-classification adjustment on frozen FP3 forecasts."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
from statistics import mean

import pandas as pd

from scripts.fp3_fantasy_shadow import _lock
from scripts.prelock_fantasy_backtest import actual_points, active, capture, capture_index, key, read, score_arm, timestamp
from src.app_services.beta import digest, verified_snapshot
from src.fantasy_market import archive_root, latest_tools_payload, number
from src.fantasy_team import market_assets
from src.model_config import fantasy_scoring_for_season


def labels(payload, *, before_round=None, only_round=None):
    """Use explicit race-scoring components, not the provider's generic DNF flag."""
    for round_key, result in payload['seasonResult']['raceResults'].items():
        round_number = int(round_key)
        if (before_round is not None and round_number >= before_round
                or only_round is not None and round_number != only_round):
            continue
        for asset in result['drivers']:
            race = (asset.get('raceResult') or {}).get('R') or {}
            nc, dsq, points = (number((race.get(k) or {}).get('points')) for k in
                               ('notClassifiedPoints', 'disqualifiedPoints', 'totalPoints'))
            if asset.get('raceDnf') is None or nc is None or dsq != 0 or points is None:
                continue
            yield round_number, asset['abbreviation'], str(asset['constructorId']), nc < 0, points


def rates(history, *, prior_entries=30):
    """Empirical field rate with a small beta prior; shrink teams to the field."""
    counts, misses = Counter(), Counter()
    for _, _, team, nc, _ in history:
        counts[team] += 1
        misses[team] += int(nc)
    field = (sum(misses.values()) + 1) / (sum(counts.values()) + 2)
    return field, {team: (misses[team] + prior_entries * field) / (count + prior_entries)
                   for team, count in counts.items()}


def adjust(drivers, teams, old_probabilities, new_probabilities, penalty):
    """Replace the expected points of the penalty only, including in each constructor."""
    team_delta = Counter()
    adjusted = []
    for asset in drivers:
        code = asset['code']
        delta = penalty * (new_probabilities[code] - old_probabilities[code])
        team_delta[asset['team']] += delta
        adjusted.append({**asset, 'points': asset['points'] + delta})
    return adjusted, [{**asset, 'points': asset['points'] + team_delta[asset['team']]} for asset in teams]


def evaluate(root, path, archive, index, tools_actual):
    shadow = read(path)
    context = shadow['context']
    year, round_number = context['year'], context['round']
    if context['session'] != 'FP3' or set(context['available_sessions']) - {'FP1', 'FP2', 'FP3'}:
        raise ValueError('Only standard-weekend FP3 forecasts are eligible.')
    folder = root / 'outputs/app_runs' / shadow['source_job']
    manifest = verified_snapshot(folder)
    constructor_path = folder / 'source/fantasy_constructor_summary.csv'
    lock = _lock(root, context)
    cutoff = timestamp(context['data_cutoff_utc'])
    published = timestamp(manifest['created_at_utc'])
    quote_time = timestamp(shadow['quote_captured_at'])
    if (context != manifest['context'] or manifest['category'] != 'prospective'
            or not cutoff <= published < lock or not quote_time <= published
            or lock != timestamp(shadow['lock_utc'])
            or digest(folder / 'frozen/manifest.json') != shadow['source_manifest_sha256']
            or digest(constructor_path) != shadow['constructor_source_sha256']):
        raise ValueError('Forecast, constructor source or pre-lock timing failed verification.')
    quote_rows, quote_source = capture(archive, (r for r in index[round_number] if r[0] == quote_time),
        status='unavailable', year=year, round_number=round_number, event=context['event'])
    quote = [r for r in quote_rows if active(r)]
    if (len(quote) != len({r['code'] for r in quote})
            or {r['code']: str(r['asset_id']) for r in quote} != shadow['quote_asset_ids']):
        raise ValueError('Frozen market asset set differs.')
    after, result_source = capture(archive, (r for r in index[round_number]
                   if timestamp(context['race_start_utc']) < r[0] <= datetime.now(timezone.utc)),
        status='completed', year=year, round_number=round_number, event=context['event'])
    official = actual_points(after)
    actual = {r['code']: official[key(r)] for r in quote}
    selected_ids = {key(r) for r in quote if r['asset_type'] == 'driver'}
    official_race = {r['code']: number(r['race_points']) for r in after if key(r) in selected_ids}
    outcome = {code: nc for _, code, _, nc, points in labels(tools_actual, only_round=round_number)
               if points == official_race.get(code)}

    raw_drivers = pd.read_csv(folder / 'frozen/simulation_summary.csv')
    raw_teams = pd.read_csv(constructor_path)
    drivers, teams, missing = market_assets(quote, raw_drivers, raw_teams)
    if (missing or len(drivers + teams) != len(quote) or
            {a['code'] for a in drivers + teams} != set(actual) or
            not {a['code'] for a in drivers}.issubset(outcome)):
        raise ValueError(f'Incomplete paired roster. Missing prices: {missing}; '
                         f'unverified race components: {sorted({a["code"] for a in drivers} - set(outcome))}.')
    tools_pre = latest_tools_payload(root, year, as_of=cutoff)
    if tools_pre is None:
        raise ValueError('No Fantasy history captured by the feature cutoff.')
    training = list(labels(tools_pre, before_round=round_number))
    if len({r[0] for r in training}) < 5:
        raise ValueError('Not enough pre-cutoff races for NC calibration.')
    field, by_team = rates(training)
    rules = fantasy_scoring_for_season(year)
    penalty = float(rules['dnf_penalty'])
    original = {r.Driver: r.avg_dnf_penalty / penalty for r in raw_drivers.itertuples()}
    if any(not 0 <= p <= 1 for p in original.values()):
        raise ValueError('Original penalty is not a valid non-classification proxy.')
    teams_to_code = {a['team']: a['code'] for a in teams}
    policies = {'frozen': original, 'field_nc': {c: field for c in original},
                'shrunk_team_nc': {a['code']: by_team.get(teams_to_code[a['team']], field) for a in drivers}}
    results = {}
    for name, probability in policies.items():
        dd, tt = adjust(drivers, teams, original, probability, penalty)
        team = score_arm(sorted(dd, key=lambda a: a['code']), sorted(tt, key=lambda a: a['code']),
                         actual, rules['team'], None)
        results[name] = {**team, 'nc_brier': mean((p - outcome[c]) ** 2 for c, p in probability.items()),
                         'expected_nc': sum(probability.values())}
    for result in results.values():
        result['vs_frozen'] = round(result['actual_net_points'] - results['frozen']['actual_net_points'], 2)
    return {'event': context['event'], 'round': round_number, 'job': folder.name, 'cutoff': cutoff.isoformat(),
            'quote': quote_source, 'actual': result_source, 'training_rounds': sorted({r[0] for r in training}),
            'field_nc': field, 'actual_nc': sum(outcome[c] for c in original), 'policies': results}


def run(root, year, out):
    archive = archive_root(root)
    index = capture_index(archive, year)
    tools_actual = latest_tools_payload(root, year)
    if not tools_actual:
        raise ValueError('Verified Fantasy Tools result archive is unavailable.')
    records, skipped = [], []
    for mode in ('prospective', 'retrospective'):
        for path in sorted((root / 'outputs/fp3_fantasy_shadow' / mode).glob('*.json')):
            try:
                if read(path)['context']['year'] == year:
                    result = evaluate(root, path, archive, index, tools_actual)
                    if not any(row['round'] == result['round'] for row in records):
                        records.append(result)
            except (KeyError, ValueError, OSError, TypeError) as exc:
                skipped.append({'archive': path.stem, 'reason': str(exc)})
    records.sort(key=lambda row: row['round'])
    report = {'year': year, 'scope': 'retrospective scoring-only diagnostic; fresh $100m drafts',
              'records': records, 'skipped': skipped}
    if records:
        report['summary'] = {name: {k: mean(r['policies'][name][k] for r in records)
                             for k in ('actual_net_points', 'vs_frozen', 'nc_brier', 'expected_nc')}
                             for name in records[0]['policies']}
    out.mkdir(parents=True, exist_ok=False)
    (out / 'report.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(json.dumps({'output': str(out), 'races': len(records), 'summary': report.get('summary'),
                      'skipped': skipped}, indent=2))
    return 0 if records else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--year', type=int, default=2026)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    root = Path.cwd()
    output = args.output or root / 'outputs/fantasy_nc_experiment' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    raise SystemExit(run(root, args.year, output))
