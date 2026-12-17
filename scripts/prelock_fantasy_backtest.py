"""Backtest frozen pre-lock Fantasy decisions against official completed scores."""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean
from urllib.request import urlopen

import pandas as pd

from scripts.fp3_fantasy_shadow import _lock, _publish
from src.app_services.beta import digest, verified_snapshot
from src.app_services.fantasy_decisions import review_lineups, transfer_comparison
from src.fantasy_market import _capture_rows, archive_root, instant, number
from src.fantasy_team import market_assets, pick_teams, team_key
from src.model_config import fantasy_scoring_for_season

ARMS = ('fixed_grid', 'sampled_grid', 'practice_grid')
STAGES = ('FP2', 'FP3')
SOURCE = Path('outputs/practice_grid_trial/prospective')
BOXBOX_SOURCE = 'https://boxboxf1fantasy.com/data/predictions.json'
BOXBOX_ARCHIVE = Path('outputs/fantasy_backtest/boxbox')
BOXBOX_PRELOCK_PHASES = {'pre_fp', 'post_fp', 'post_fp1', 'post_fp2', 'post_fp3'}
FINAL_DECISION_LEAD = timedelta(minutes=15)


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def finite(value):
    result = number(value)
    if result is None:
        raise ValueError('Missing or invalid numeric value.')
    return result


def key(row):
    return row['asset_type'], str(row['asset_id'])


def active(row):
    return str(row['is_active']).lower() in {'true', '1'}


def timestamp(value):
    result = instant(value)
    if result is None:
        raise ValueError('Missing or invalid timestamp.')
    return result


def capture_index(archive, year):
    groups = {}
    for path in sorted((archive / 'captures').glob(f'*_official_{year}_*/manifest.json'), reverse=True):
        match = path.parent.name.split(f'_official_{year}_', 1)[1]
        round_number = int(match.split('_', 1)[0])
        manifest = read(path)
        stamp = timestamp(manifest['captured_at'])
        groups.setdefault(round_number, []).append((stamp, path, manifest))
    return {r: sorted(items, key=lambda item: item[:2], reverse=True) for r, items in groups.items()}


def capture(archive, candidates, *, status, year, round_number, event=None):
    for stamp, path, manifest in candidates:
        rows = _capture_rows(archive, manifest)
        if not rows or not all(r['points_status'] == status for r in rows):
            continue
        if any((r['source'], int(r['season']), int(r['round']), timestamp(r['captured_at'])) !=
               ('official', year, round_number, stamp) or (event and r['event'] != event) for r in rows):
            raise ValueError('Official archive identity or timestamp mismatch.')
        return rows, {'capture': path.parent.name, 'captured_at': stamp.isoformat(),
                      'rows_sha256': manifest['rows_sha256']}
    raise ValueError(f'No {status} official Fantasy capture for round {round_number}.')


def boxbox_points(projection, quote):
    def constructor(name):
        normalized = team_key(name)
        return 'redbull' if normalized == 'redbullracing' else normalized

    expected = {}
    for kind, rows in (('driver', projection['drivers']), ('constructor', projection['constructors'])):
        for row in rows:
            identity = row['asset_id'] if kind == 'driver' else constructor(row['name'])
            asset = kind, identity
            if not identity or asset in expected:
                raise ValueError('Duplicate or missing BoxBox asset identity.')
            expected[asset] = finite(row['expected_points'])

    official = {(r['asset_type'], r['code'] if r['asset_type'] == 'driver' else constructor(r['name'])):
                r['code'] for r in quote}
    if len(official) != len(quote) or expected.keys() != official.keys():
        raise ValueError('BoxBox projections do not match the complete official roster.')
    return {code: expected[identity] for identity, code in official.items()}


def validate_boxbox(projection, quote, year, captured_at, lock):
    event_dates = {(r['event'], r['race_start'].split('T', 1)[0]) for r in quote}
    if (event_dates != {(projection['race'], projection['date'])} or projection['season'] != year
            or projection['is_sprint_weekend'] is not False):
        raise ValueError('BoxBox event identity does not match the official standard weekend.')
    generated = timestamp(projection['generated_at'])
    exported = timestamp(projection['exported_at'])
    simulated = timestamp(projection['simulation_generated_at'])
    if (projection['phase'] not in BOXBOX_PRELOCK_PHASES or not
            lock - timedelta(days=7) <= simulated <= generated <= exported <= captured_at < lock):
        raise ValueError('BoxBox phase or timestamps are ineligible for pre-lock scoring.')
    return boxbox_points(projection, quote)


def capture_boxbox(root, year, round_number):
    archive = archive_root(root)
    candidates = capture_index(archive, year).get(round_number, [])
    now = datetime.now(timezone.utc)
    rows, _ = capture(archive, (entry for entry in candidates if entry[0] <= now),
                      status='unavailable', year=year, round_number=round_number)
    quote = [r for r in rows if active(r)]
    if not quote:
        raise ValueError('No active official market assets for BoxBox capture.')
    lock = _lock(root, {'year': year, 'round': round_number, 'event': quote[0]['event']})
    if now >= lock:
        raise ValueError('Official Fantasy lock has passed.')
    with urlopen(BOXBOX_SOURCE, timeout=20) as response:
        payload = response.read(1_000_001)
    captured_at = datetime.now(timezone.utc)
    if len(payload) > 1_000_000:
        raise ValueError('BoxBox projections exceeded the expected response size.')
    source = json.loads(payload)
    projection = {k: source[k] for k in ('season', 'race', 'date', 'round', 'is_sprint_weekend',
                                         'phase', 'generated_at', 'exported_at', 'simulation_generated_at')}
    for group, identity in (('drivers', 'asset_id'), ('constructors', 'name')):
        projection[group] = [{identity: row[identity], 'expected_points': row['expected_points']}
                             for row in source[group]]
    validate_boxbox(projection, quote, year, captured_at, lock)
    stem = captured_at.strftime('%Y%m%dT%H%M%S%fZ')
    folder = root / BOXBOX_ARCHIVE / f'{year}_{round_number:02}'
    _publish(folder, stem, {'captured_at': captured_at.isoformat(), 'source': BOXBOX_SOURCE,
                            'response_sha256': sha256(payload).hexdigest(), 'projection': projection})
    return folder / f'{stem}.json'


def boxbox_at(root, quote, year, round_number, available, lock):
    folder = root / BOXBOX_ARCHIVE / f'{year}_{round_number:02}'
    reason = 'No BoxBox snapshot captured by this checkpoint.'
    # Filenames use UTC capture time in descending chronological order.
    for path in sorted(folder.glob('*.json'), reverse=True):
        try:
            record = read(path)
            captured_at = timestamp(record['captured_at'])
            if captured_at > available:
                continue
            if record['source'] != BOXBOX_SOURCE or path.stem != captured_at.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'):
                raise ValueError('BoxBox snapshot source or capture timestamp differs.')
            projection = record['projection']
            points = validate_boxbox(projection, quote, year, captured_at, lock)
            return points, {'status': 'paired', 'file': path.name, 'sha256': digest(path),
                            'captured_at': captured_at.isoformat(), 'source': BOXBOX_SOURCE,
                            **{k: projection[k] for k in ('phase', 'round', 'generated_at', 'exported_at')}}
        except (OSError, ValueError, KeyError, TypeError) as exc:
            reason = str(exc)
    return None, {'status': 'unavailable', 'reason': reason}


def actual_points(rows, *, standard_sessions_only=False):
    points = {}
    for row in rows:
        value = number(row['actual_points'])
        if value is not None and standard_sessions_only:
            quali, race = (number(row[column]) for column in ('qualifying_points', 'race_points'))
            value = quali + race if quali is not None and race is not None else None
        if value is not None:
            if key(row) in points:
                raise ValueError('Duplicate official scores for one asset.')
            points[key(row)] = value
    return points


def recent_form(archive, index, year, round_number, at, count=3):
    tables, evidence = [], []
    for prior_round in sorted((r for r in index if r < round_number), reverse=True):
        try:
            rows, source = capture(archive, (entry for entry in index[prior_round] if entry[0] <= at),
                                   status='completed', year=year, round_number=prior_round)
        except ValueError as exc:
            if str(exc).startswith('No completed official Fantasy capture'):
                continue
            raise
        if any(timestamp(r['race_start']) >= at for r in rows):
            raise ValueError('Recent-form points are not available before the decision.')
        tables.append(actual_points([r for r in rows if active(r)], standard_sessions_only=True))
        evidence.append({'round': prior_round, **source})
        if len(tables) == count:
            return tables, evidence
    raise ValueError(f'Need {count} earlier completed rounds with pre-decision captures.')


def held_plan(root, context, lock, at, *, team_slot='T2'):
    plans = []
    for path in sorted((root / 'outputs/fantasy_decisions').glob('*.json')):
        try:
            record = read(path)
            # A saved comparison is a recommendation, never confirmation that a team was applied.
            if record.get('version') in (3, 4) and record.get('record_type') != 'starting_team':
                continue
            if (record.get('team_slot') or 'T2') != team_slot:
                continue
            event = record.get('weekend', {})
            if (event.get('season'), event.get('round'), event.get('event')) != (
                context['year'], context['round'], context['event']
            ):
                continue
            stamp = timestamp(record['saved_at'])
            if not stamp <= at < lock or timestamp(event['lock']) != lock:
                continue
            plan = record['plan']
            if plan['current'] and plan['boost'] and plan['held_boost']:
                plans.append((stamp, path, plan))
        except (AttributeError, KeyError, OSError, TypeError, ValueError):
            continue
    return max(plans, key=lambda item: item[:2]) if plans else None


def realised(lineup, actual, multiplier):
    boost = actual[lineup['boost']]
    subtotal = sum(actual[asset] for asset in lineup['assets'])
    penalty = lineup['transfer_penalty']
    return {'actual_net_points': round(subtotal + (multiplier - 1) * boost + penalty, 2),
            'boost_actual_bonus': round((multiplier - 1) * boost, 2),
            'boost_regret': round((multiplier - 1) * (max(actual[c] for c in lineup['drivers']) - boost), 2)}


def score_arm(drivers, teams, actual, rules, plan):
    current = plan['current'] if plan else []
    team, = pick_teams(drivers, teams, budget=None if plan else rules['budget'], current=current,
                       bank=plan['bank'] if plan else None, free_transfers=plan['free_transfers'] if plan else None,
                       include=plan['include'] if plan else (), exclude=plan['exclude'] if plan else (),
                       rules=rules, top=1)
    driver_codes = [a['code'] for a in team['drivers']]
    selection = {'drivers': driver_codes, 'assets': driver_codes + [a['code'] for a in team['constructors']],
                 **{k: team[k] for k in ('cost', 'boost', 'expected_points', 'transfer_penalty',
                                        'transfers_in', 'transfers_out')}}
    driver_mae = sum(abs(a['points'] - actual[a['code']]) for a in drivers) / len(drivers)
    constructor_mae = sum(abs(a['points'] - actual[a['code']]) for a in teams) / len(teams)
    return {**selection, **realised(selection, actual, rules['boost_multiplier']),
            'driver_points_mae': round(driver_mae, 4), 'constructor_points_mae': round(constructor_mae, 4)}


def evaluate(root, path, index, *, packet=None, decision_at=None):
    if packet is None:
        packet = read(path)
    context = packet['context']
    year, round_number, event = (context[k] for k in ('year', 'round', 'event'))
    stage = context['session']
    archive = archive_root(root)
    lock = _lock(root, context)
    available, price_at = (timestamp(packet[k]) for k in ('available_at_utc', 'price_at'))
    cutoff = available if decision_at is None else decision_at
    if not available <= cutoff < lock:
        raise ValueError('Local forecast is unavailable at the decision cutoff.')
    forecast = root / 'outputs/app_runs' / path.stem
    manifest = verified_snapshot(forecast)
    if (stage not in STAGES or set(context['available_sessions']) - {'FP1', 'FP2', 'FP3'} or
            stage not in context['available_sessions'] or context != manifest['context'] or
            manifest['category'] != 'prospective' or
            digest(forecast / 'frozen/manifest.json') != packet['source_manifest_sha256'] or
            lock != timestamp(packet['lock_utc']) or
            not timestamp(context['data_cutoff_utc']) <= timestamp(manifest['created_at_utc']) <= available < lock
            or not lock - timedelta(days=7) <= price_at <= available):
        raise ValueError('Not a verified, standard-weekend pre-lock practice capture.')
    practice_key = f'{year}_{round_number:02}_{stage}'
    practice_matches = [p for p in (root / 'outputs/practice_collection' / practice_key).glob('*/manifest.json')
                        if digest(p) == packet['practice_manifest_sha256']]
    if len(practice_matches) != 1:
        raise ValueError('The exact pre-lock practice packet could not be verified.')
    practice_path, = practice_matches
    practice = read(practice_path)
    if (practice['context'] != context or not timestamp(practice['captured_at_utc']) <= available
            or any(digest(practice_path.parent / name) != practice['files'][name]
                   for name in ('laps.csv', 'collection.json'))):
        raise ValueError('Practice packet timing, context or checksums differ.')
    model_path = root / 'outputs/practice_grid_trial' / f'{year}_archive_fit.json'
    model = read(model_path)
    if (digest(model_path) != packet['model_sha256'] or model['season'] != year
            or model['through_round'] >= round_number or stage not in model['models']):
        raise ValueError('Qualifying model checksum or training cutoff is invalid.')

    rows, quote_source = capture(archive, (entry for entry in index[round_number] if entry[0] == price_at),
                                 status='unavailable', year=year, round_number=round_number, event=event)
    quote = [r for r in rows if active(r)]
    by_code = {r['code']: r for r in quote}
    if (not quote or len(quote) != len(by_code) or len({key(r) for r in quote}) != len(quote)
            or len(packet['quote']) != len(quote)
            or any(r['code'] not in by_code or any(str(by_code[r['code']][k]) != str(r[k])
                   for k in ('asset_type', 'asset_id', 'name', 'price')) for r in packet['quote'])
            or len({r['code'] for r in packet['quote']}) != len(quote)
            or any(finite(r['price']) <= 0 for r in quote)):
        raise ValueError('The saved quote does not match a complete pre-lock market.')
    forecast_quote_source = quote_source
    if decision_at is not None:
        rows, quote_source = capture(archive, (
            entry for entry in index[round_number] if price_at <= entry[0] <= cutoff
        ), status='unavailable', year=year, round_number=round_number, event=event)
        quote = [r for r in rows if active(r)]
        if (len(quote) != len(by_code) or
                {r['code']: key(r) for r in quote} != {code: key(r) for code, r in by_code.items()} or
                any(finite(r['price']) <= 0 for r in quote)):
            raise ValueError('The decision-time market roster differs from the forecast roster or has invalid prices.')
        by_code = {r['code']: r for r in quote}

    form, form_sources = recent_form(archive, index, year, round_number, cutoff)
    form_points = {}
    for row in quote:
        history = [table[key(row)] for table in form if key(row) in table]
        if not history:
            raise ValueError(f'No earlier Fantasy score for {row["code"]}.')
        form_points[row['code']] = sum(history) / len(history)
    result_rows, actual_source = capture(archive, (
        entry for entry in index[round_number]
        if timestamp(context['race_start_utc']) < entry[0] <= datetime.now(timezone.utc)
    ), status='completed', year=year, round_number=round_number, event=event)
    official = actual_points(result_rows)
    if any(key(row) not in official for row in quote):
        raise ValueError('Official completed results do not cover the full pre-lock roster.')
    actual = {row['code']: official[key(row)] for row in quote}

    rules = fantasy_scoring_for_season(year)['team']
    saved = held_plan(root, context, lock, cutoff)
    plan = saved[2] if saved else None
    if plan and (not isinstance(plan['free_transfers'], int) or plan['free_transfers'] < 0
                 or finite(plan['bank']) < 0 or len(set(plan['current'])) != len(plan['current'])):
        raise ValueError('Invalid held-team budget or transfers.')
    policies = {}
    projections = {}
    pool = None
    for name in ARMS:
        arm = packet['arms'][name]
        drivers, teams, missing = market_assets(quote, pd.DataFrame(arm['drivers']), pd.DataFrame(arm['constructors']))
        if (missing or len(drivers + teams) != len(quote)
                or {a['code'] for a in drivers + teams} != set(by_code)):
            raise ValueError(f'{name}: incomplete priced projections.')
        # Stable ordering gives all policies the same tie-breaking.
        drivers = sorted(drivers, key=lambda a: a['code'])
        teams = sorted(teams, key=lambda a: a['code'])
        policies[name] = score_arm(drivers, teams, actual, rules, plan)
        projections[name] = {'drivers': drivers, 'constructors': teams}
        pool = (drivers, teams)
    external_points, external = boxbox_at(root, quote, year, round_number, cutoff, lock)
    for name, points in (('recent_form', form_points), ('boxbox', external_points)):
        if points is not None:
            priced = ([{**a, 'points': points[a['code']]} for a in group] for group in pool)
            policies[name] = score_arm(*priced, actual, rules, plan)

    if plan:
        driver_codes = [a['code'] for a in pool[0] if a['code'] in plan['current']]
        if plan['held_boost'] not in driver_codes:
            raise ValueError('Saved 2x choice is not a held driver.')
        keep = {'assets': plan['current'], 'drivers': driver_codes, 'boost': plan['held_boost'],
                'cost': round(sum(finite(by_code[c]['price']) for c in plan['current']), 2),
                'transfer_penalty': 0, 'transfers_in': [], 'transfers_out': []}
        policies['keep'] = {**keep, **realised(keep, actual, rules['boost_multiplier'])}
    for policy in policies.values():
        score = policy['actual_net_points']
        policy['vs_recent_form'] = round(score - policies['recent_form']['actual_net_points'], 2)
        policy['vs_fixed_grid'] = round(score - policies['fixed_grid']['actual_net_points'], 2)
        policy['vs_keep'] = round(score - policies['keep']['actual_net_points'], 2) if plan else None
    transfer_decision = None
    if plan:
        primary = 'fixed_grid'
        lineups, multiplier = transfer_comparison(projections, plan, primary, rules=rules)
        references = {name: policies[name] for name in ('practice_grid', 'recent_form', 'boxbox') if name in policies}
        reference_scores = review_lineups({'Keep': lineups['Keep'], **references}, actual, multiplier)
        transfer_decision = {'primary': primary, 'lineups': lineups,
                             'actual': review_lineups(lineups, actual, multiplier),
                             'references': references,
                             'reference_actual': {name: reference_scores[name] for name in references}}
    return {'year': year, 'round': round_number, 'event': event, 'stage': stage, 'forecast_job': path.stem,
            'available_at': available.isoformat(), 'lock': lock.isoformat(), 'packet_sha256': digest(path),
            'decision_at': cutoff.isoformat(), 'seconds_to_lock': (lock - cutoff).total_seconds(), 'boxbox': external,
            'trial_model_sha256': packet['model_sha256'], 'source_forecast_sha256': packet['source_manifest_sha256'],
            'quote': quote_source, 'forecast_quote': forecast_quote_source, 'actual': actual_source, 'form': form_sources,
            'mode': 'held_team' if plan else 'fresh_team_100m_no_transfer_penalties',
            'held_plan': {'file': saved[1].name, 'sha256': digest(saved[1])} if saved else None,
            'transfer_decision': transfer_decision,
            'policies': policies}


def final_comparisons(root, index, candidates):
    records, skipped = [], []
    for round_number, forecasts in sorted(candidates.items()):
        context = forecasts[0][2]['context']
        try:
            cutoff = _lock(root, context) - FINAL_DECISION_LEAD
        except (OSError, ValueError, KeyError, TypeError) as exc:
            skipped.append({'round': round_number, 'reason': str(exc)})
            continue
        eligible = sorted((entry for entry in forecasts if entry[0] <= cutoff),
                          key=lambda entry: entry[:2], reverse=True)
        if not eligible:
            skipped.append({'round': round_number, 'decision_at': cutoff.isoformat(),
                            'reason': 'No local forecast was available at the final decision cutoff.'})
        for _, path, packet in eligible:
            try:
                records.append(evaluate(root, path, index, packet=packet, decision_at=cutoff))
            except (OSError, ValueError, KeyError, TypeError) as exc:
                skipped.append({'round': round_number, 'forecast_job': path.stem,
                                'decision_at': cutoff.isoformat(), 'reason': str(exc)})
            else:
                break
    return records, skipped


def write_lineups(path, records, *, final=False):
    rows = []
    for record in records:
        context = {k: record[k] for k in ('round', 'event', 'stage', 'mode')}
        if final:
            context.update(decision_at=record['decision_at'], local_available_at=record['available_at'],
                           boxbox_phase=record['boxbox'].get('phase'),
                           boxbox_captured_at=record['boxbox'].get('captured_at'))
        rows.extend({**context, 'policy': name, **policy} for name, policy in record['policies'].items())
    pd.DataFrame(rows).to_csv(path, index=False)


def paired_points(records, *, final=False):
    """Summarise race-level decision differences on shared inputs and cutoffs."""
    pairs = defaultdict(dict)
    for record in records:
        policies = record['policies']
        stage = 'final_prelock' if final else record['stage']
        for name in ARMS:
            for reference in ('fixed_grid', 'keep', 'recent_form', 'boxbox'):
                if name == reference or name not in policies or reference not in policies:
                    continue
                delta = (policies[name]['actual_net_points'] - policies[reference]['actual_net_points'])
                pairs[(stage, record['mode'], name, reference)][record['round']] = round(delta, 2)
    return [{'checkpoint': stage, 'mode': mode, 'policy': policy, 'comparison': reference,
             'paired_races': len(deltas), 'mean_net_points_difference': round(mean(deltas.values()), 2),
             'race_differences': [{'round': round_number, 'net_points_difference': deltas[round_number]}
                                  for round_number in sorted(deltas)]}
            for (stage, mode, policy, reference), deltas in sorted(pairs.items())]


def run(root, output, year):
    index = capture_index(archive_root(root), year)
    reports, skipped, candidates = [], [], {}
    for path in sorted((root / SOURCE).glob('*.json')):
        try:
            packet = read(path)
            context = packet['context']
            if context['year'] == year:
                available = timestamp(packet['available_at_utc'])
                candidates.setdefault(context['round'], []).append((available, path, packet))
                reports.append(evaluate(root, path, index, packet=packet))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            skipped.append({'forecast_job': path.stem, 'reason': str(exc)})
    chosen = {}
    for record in reports:
        pair = record['round'], record['stage']
        if pair not in chosen or record['available_at'] > chosen[pair]['available_at']:
            chosen[pair] = record
    records = [chosen[pair] for pair in sorted(chosen)]
    paired = [r for r in records if r['boxbox']['status'] == 'paired']
    final, final_skipped = final_comparisons(root, index, candidates)
    result = {'schema_version': 5, 'season': year, 'races': len({r['round'] for r in records}),
              'boxbox_paired_races': len({r['round'] for r in paired}), 'boxbox_paired_stages': len(paired),
              'records': records, 'skipped': skipped, 'paired_points': paired_points(records),
              'final_prelock': {'lead_minutes': FINAL_DECISION_LEAD.total_seconds() / 60,
                                'records': final, 'skipped': final_skipped, 'paired_points': paired_points(final, final=True),
                                'boxbox_paired_races': sum(r['boxbox']['status'] == 'paired' for r in final)},
              'scope': 'Captured standard weekends only; FP2 and FP3 are not independent races.'}
    output.mkdir(parents=True, exist_ok=False)
    (output / 'report.json').write_text(json.dumps(result, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    write_lineups(output / 'lineups.csv', records)
    write_lineups(output / 'final_prelock_lineups.csv', final, final=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, default=Path.cwd())
    parser.add_argument('--year', type=int, default=2026)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--capture-boxbox', type=int, metavar='OFFICIAL_ROUND',
                        help='Capture current BoxBox projections before official Fantasy lock.')
    args = parser.parse_args()
    if args.capture_boxbox is not None:
        if args.output is not None:
            parser.error('--output is only used for the backtest report')
        try:
            print(capture_boxbox(args.workspace, args.year, args.capture_boxbox))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            parser.exit(1, f'BoxBox capture failed: {exc}\n')
        return 0
    output = args.output or args.workspace / 'outputs/fantasy_backtest' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    report = run(args.workspace, output, args.year)
    print(json.dumps({'output': str(output), 'races': report['races'], 'stages': len(report['records']),
                      'boxbox_paired_races': report['boxbox_paired_races'],
                      'boxbox_paired_stages': report['boxbox_paired_stages'],
                      'final_prelock_races': len(report['final_prelock']['records']),
                      'final_boxbox_paired_races': report['final_prelock']['boxbox_paired_races'],
                      'skipped': report['skipped']}, indent=2))
    return 0 if report['records'] or report['final_prelock']['records'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
