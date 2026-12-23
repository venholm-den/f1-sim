"""Compare pre-lock Fantasy choices and evaluate locally saved decisions."""
from __future__ import annotations

import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from uuid import uuid4

import pandas as pd

from src.app_services.automation_feed import forecast_feed
from src.fantasy_draws import FANTASY_DRAWS_FILE, compare_with_keep
from src.fantasy_market import (MARKET_REFRESH_INTERVAL, OFFICIAL, archive_root, fantasy_lock_session, history,
                                instant, number, official_weekends, utc_now)
from src.fantasy_team import market_assets, pick_teams
from src.fantasy_seed_checks import SEED_FILE, load_seed_checks
from src.fantasy_stability import batch_stability, seed_stability
from src.model_config import FANTASY_SCORING
from src.sprint import (FIA_SPRINT_GRID_SOURCE, FP1_GRID_SOURCE, SQ_GRID_SOURCE, SPRINT_GRID_FILE,
                        complete_sprint_grid, official_sprint_grid, valid_fia_sprint_evidence)


STANDARD_STAGES = ('FP2', 'FP3')
SPRINT_STAGES = ('FP1', 'SQ', 'FIA')
TEAM_SLOTS = ('T1', 'T2', 'T3')
# T3 is run by the tool: each weekend it starts from its own frozen pick.
TOOL_SLOT = 'T3'
TOOL_NAME = 'Tool team'
KEEP = 'Keep'
BOOST_ONLY = 'Boost only'
FREE = 'Free transfers'
PAID_ALLOWED = 'Paid transfers allowed'
DRAFT = 'Best draft'
CONSTRUCTOR_SUMMARY = 'fantasy_constructor_summary.csv'


def _weekend(workspace, now):
    options = []
    for path in (archive_root(workspace) / 'schedules').glob('*.json'):
        try:
            payload = json.loads(path.read_text(encoding='utf-8'))
            weekends = official_weekends(payload)
        except (OSError, KeyError, TypeError, ValueError):
            continue
        for (year, round_number), sessions in weekends.items():
            race = next((row for row in sessions if row['SessionType'] == 'Race'), None)
            session = fantasy_lock_session(year, sessions)
            lock = instant(session['SessionStartDateISO8601']) if session else None
            race_start = instant(race['SessionStartDateISO8601']) if race else None
            if lock and race_start and now < race_start and lock < race_start:
                options.append((lock, {'season': year, 'round': round_number, 'event': race['MeetingName'],
                                       'lock': lock.isoformat(), 'open': now < lock,
                                       'lock_source': {'url': f'{OFFICIAL}/feeds/schedule/raceday_en.json',
                                                       'session': session['SessionType'],
                                                       'published_start': session['SessionStartDateISO8601']},
                                       'sprint': any(row['SessionType'] in {'Sprint', 'Sprint Qualifying', 'Sprint Shootout'}
                                                     for row in sessions)}))
    if options:
        return min(options, key=lambda item: (not item[1]['open'], item[0]))[1]
    return None


def _week_rows(rows, event):
    return [row for row in rows if row['source'] == 'official'
            and int(row['season']) == event['season'] and int(row['round']) == event['round']
            and row.get('event', event['event']) == event['event']]


def _save(local, data, saved_at):
    archive = Path(local) / 'outputs/fantasy_decisions'
    archive.mkdir(parents=True, exist_ok=True)
    path = archive / f'{saved_at:%Y%m%dT%H%M%S%f}_{uuid4().hex}.json'
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps({**data, 'saved_at': saved_at.isoformat(), 'version': 1},
                                    indent=2, allow_nan=False), encoding='utf-8')
    os.replace(temporary, path)


def _starting_snapshots(local, event, now):
    saved = {}
    if not event:
        return saved
    for path in sorted((Path(local) / 'outputs/fantasy_decisions').glob('*.json'), reverse=True):
        try:
            record = json.loads(path.read_text(encoding='utf-8'))
            stamp = instant(record['saved_at'])
            if not stamp or stamp > now:
                continue
            if any(record['weekend'][key] != event[key] for key in ('season', 'round', 'event')):
                continue
            slot = record.get('team_slot')
            if slot is None and 'input_source' in record:
                slot = 'T2'
            if (slot in TEAM_SLOTS and slot not in saved and record['plan']['current']
                    and (record.get('record_type') == 'starting_team' or 'input_source' in record)):
                saved[slot] = {key: record[key] for key in ('plan', 'saved_at')}
                saved[slot]['name'] = record.get('team_name', '')
        except (OSError, ValueError, TypeError, KeyError):
            continue
        if len(saved) == len(TEAM_SLOTS):
            break
    return saved


def starting_team(local, market_workspace, slot=None, plan=None, expected_weekend=None):
    now = utc_now()
    event = _weekend(market_workspace, now)
    saved = _starting_snapshots(local, event, now)
    assets = {}
    if event:
        rows, _, _ = history(market_workspace)
        quotes = [r for r in _week_rows(rows, event) if r['points_status'] == 'unavailable'
                  and instant(r['captured_at']) and instant(r['captured_at']) <= now]
        if quotes:
            quoted_at = max((r['captured_at'] for r in quotes), key=instant)
            for row in (r for r in quotes if r['captured_at'] == quoted_at):
                active = str(row['is_active']).lower() in {'true', '1'}
                old = assets.get(row['code'])
                if old is None or (active and not old['active']):
                    assets[row['code']] = {**row, 'active': active}
    if plan is not None:
        if slot not in TEAM_SLOTS:
            raise ValueError('Choose T1, T2 or T3.')
        if not event or not event['open']:
            raise ValueError('Fantasy team lock has passed or the next deadline is unavailable.')
        if event != expected_weekend:
            raise ValueError('The Fantasy weekend changed. Reopen Fantasy before saving.')
        current = plan['current']
        unknown = set(current) - assets.keys()
        if unknown:
            raise ValueError('No official market entry for ' + ', '.join(sorted(unknown)) + '.')
        drivers = [code for code in current if assets[code]['asset_type'] == 'driver']
        rules = FANTASY_SCORING['team']
        if (len(current) != len(set(current)) or len(drivers) != rules['drivers']
                or len(current) - len(drivers) != rules['constructors']):
            raise ValueError('Enter five distinct drivers and two distinct constructors.')
        if (plan['held_boost'] not in drivers or not assets[plan['held_boost']]['active']):
            raise ValueError('Choose an active held driver for the current 2× boost.')
        prices = [number(assets[code]['price']) for code in current]
        if any(price is None or price <= 0 for price in prices):
            raise ValueError('A held asset has no valid official price.')
        saved_at = utc_now()
        if saved_at >= instant(event['lock']):
            raise ValueError('Fantasy team lock has passed.')
        name = saved.get(slot, {}).get('name', '') or (TOOL_NAME if slot == TOOL_SLOT else '')
        snapshot = {**plan, 'boost': True, 'include': [], 'exclude': []}
        keep = {'assets': current, 'boost': plan['held_boost'], 'cost': round(sum(prices), 2),
                'transfers_in': [], 'transfers_out': [], 'transfer_penalty': 0}
        _save(local, {'weekend': event, 'record_type': 'starting_team', 'team_slot': slot, 'team_name': name,
                      'plan': snapshot, 'quote_time': quoted_at, 'multiplier': rules['boost_multiplier'],
                      'quote': [{key: assets[code][key] for key in ('asset_id', 'asset_type', 'code', 'price')}
                                for code in current], 'lineups': {'Keep': keep}}, saved_at)
        saved[slot] = {'name': name, 'plan': snapshot, 'saved_at': saved_at.isoformat()}
    return {'weekend': event, 'saved': saved, 'assets': [{key: row[key] for key in ('code', 'name', 'asset_type', 'active')}
                                                       for row in assets.values()]}


def _sprint_grid_evidence(frozen, manifest, stage, drivers, created, lock):
    checksum = manifest['files'].get(SPRINT_GRID_FILE)
    if not checksum or CONSTRUCTOR_SUMMARY not in manifest['files']:
        raise ValueError('Waiting for a frozen Sprint grid and constructor projections.')
    raw = (frozen / SPRINT_GRID_FILE).read_bytes()
    if hashlib.sha256(raw).hexdigest() != checksum:
        raise ValueError('Frozen Sprint grid failed verification.')
    grid = json.loads(raw)
    cutoff = instant(grid.get('feature_cutoff_utc'))
    context = manifest['context']
    if (grid.get('requested_session') != stage or grid.get('grand_prix_session') != 'FP1'
            or context.get('session') != stage or instant(manifest.get('created_at_utc')) != created
            or not cutoff or not cutoff <= created < lock or cutoff != instant(context.get('data_cutoff_utc'))
            or drivers.Driver.duplicated().any()):
        raise ValueError('Sprint grid does not match the frozen forecast and its cutoff.')
    source = grid.get('source')
    if source == FIA_SPRINT_GRID_SOURCE:
        checksum_fia = manifest['files'].get('fia_context.json')
        evidence = (frozen/'fia_context.json').read_bytes() if checksum_fia else b''
        if (not checksum_fia or hashlib.sha256(evidence).hexdigest() != checksum_fia
                or context.get('session_evidence', {}).get('FP1') != 'completed_session_data'
                or not valid_fia_sprint_evidence(grid, drivers.Driver, cutoff, lock)):
            raise ValueError('Waiting for a verified FIA Sprint grid available before team lock.')
        archived = json.loads(evidence)
        tables = {name: pd.DataFrame(rows) for name, rows in archived['tables'].items()
                  if name in {'sprint_grid', 'sprint_penalties'}}
        proof = official_sprint_grid(tables, drivers.Driver, cutoff, lock)
        if (instant(archived['feature_cutoff_utc']) != cutoff or not proof
                or any(grid.get(key) != proof[key] for key in proof)):
            raise ValueError('FIA Sprint grid does not match the frozen document evidence.')
        return 'FIA', grid, checksum
    if not complete_sprint_grid(grid.get('positions'), drivers.Driver):
        raise ValueError('Sprint grid does not match the frozen driver roster.')
    completed = instant(grid.get('classification_completed_at_utc'))
    if stage == 'SQ' and source == SQ_GRID_SOURCE and completed and completed <= cutoff:
        return 'SQ', grid, checksum
    if source == FP1_GRID_SOURCE and context.get('session_evidence', {}).get('FP1') == 'completed_session_data':
        return 'FP1', grid, checksum
    raise ValueError('Waiting for a complete Sprint Qualifying classification within the cutoff.')


def _complete_market(drivers, constructors, quote):
    projected = [('driver', asset['code']) for asset in drivers]
    projected.extend(('constructor', asset['code']) for asset in constructors)
    return sorted(projected) == sorted((row['asset_type'], row['code']) for row in quote)


def selected_action(plan, sprint):
    if not plan['current']:
        return DRAFT
    return KEEP if sprint else PAID_ALLOWED


def _projections(local, market_workspace, event, quote, now, *, runs=None, draw_files=None):
    projections, notes = {}, {}
    stages = SPRINT_STAGES if event.get('sprint') else STANDARD_STAGES
    lock = instant(event['lock'])
    if runs is None:
        runs = forecast_feed(local, str(market_workspace))['runs']
    current_fia = None
    fia_index = Path(market_workspace) / 'data/fia_documents/fia_document_index.csv'
    for run in runs:
        context = run['context']
        stage = context['session']
        stamp = instant(run['created_at'])
        if (stage not in stages or (not event.get('sprint') and stage in projections)
                or context['year'] != event['season']
                or context['event'] != event['event'] or run['category'] != 'prospective'
                or not stamp or stamp >= lock or stamp > now):
            continue
        frozen = Path(run['frozen_dir'])
        drivers_path = frozen / 'simulation_summary.csv'
        try:
            manifest_bytes = (frozen / 'manifest.json').read_bytes()
            manifest = json.loads(manifest_bytes)
            frozen_context = manifest['context']
            if frozen_context.get('round') != event['round']:
                continue
            cutoff = instant(frozen_context.get('data_cutoff_utc'))
            if (not cutoff or cutoff > stamp or instant(manifest.get('created_at_utc')) != stamp
                    or manifest.get('category') != 'prospective'
                    or any(frozen_context.get(k) != context[k] for k in ('year', 'event', 'session'))):
                notes[stage] = 'Forecast identity or timing could not be verified.'
                continue
            driver_bytes = drivers_path.read_bytes()
            driver_hash = hashlib.sha256(driver_bytes).hexdigest()
            if driver_hash != manifest['files'][drivers_path.name]:
                notes[stage] = 'Frozen driver projections failed verification.'
                continue
            drivers = pd.read_csv(BytesIO(driver_bytes))
            frozen_constructors = CONSTRUCTOR_SUMMARY in manifest['files']
            teams_path = (frozen if frozen_constructors else Path(run['output_dir'])) / CONSTRUCTOR_SUMMARY
            if 'avg_fantasy_points' not in drivers or not teams_path.is_file():
                notes[stage] = 'Forecast has incomplete Fantasy projections.'
                continue
            if frozen_context.get('session_evidence', {}).get(stage) != 'completed_session_data':
                notes[stage] = f'Waiting for confirmed {stage} timing data.'
                continue
            if event.get('sprint') and ('avg_sprint_fantasy_points' not in drivers
                                        or drivers.avg_sprint_fantasy_points.map(number).isna().any()):
                notes[stage] = f'Waiting for a {stage} forecast that includes Sprint points.'
                continue
            grid, grid_hash = None, None
            if event.get('sprint') and (stage == 'SQ' or SPRINT_GRID_FILE in manifest['files']):
                try:
                    effective_stage, grid, grid_hash = _sprint_grid_evidence(
                        frozen, manifest, stage, drivers, stamp, lock)
                except ValueError as exc:
                    notes[stage] = str(exc)
                    continue
                if effective_stage == 'FIA' and fia_index.is_file():
                    if current_fia is None:
                        from src.data_sources.fia_documents import build_fia_context
                        current_fia = build_fia_context(event['season'], event['event'], path=str(fia_index),
                                                        safe_asof=True, cutoff=min(now, lock).isoformat())
                    latest = official_sprint_grid(current_fia, drivers.Driver, min(now, lock), lock)
                    if not latest or latest['document'] != grid['document']:
                        notes['FIA'] = 'Waiting for a forecast using the latest verified FIA Sprint grid.'
                        continue
                if effective_stage == 'FP1' and stage != 'FP1' and stage not in projections:
                    notes[stage] = grid['fallback_reason']
                stage = effective_stage
            if stage in projections:
                continue
            if not frozen_constructors and teams_path.stat().st_mtime > now.timestamp():
                notes[stage] = 'Constructor projections were unavailable at the decision cutoff.'
                continue
            team_bytes = teams_path.read_bytes()
            constructor_hash = hashlib.sha256(team_bytes).hexdigest()
            if frozen_constructors and constructor_hash != manifest['files'][CONSTRUCTOR_SUMMARY]:
                notes[stage] = 'Frozen constructor projections failed verification.'
                continue
            teams = pd.read_csv(BytesIO(team_bytes))
            forecast_settings = None
            config_sha = manifest['files'].get('forecast_config.json')
            if config_sha:
                config_bytes = (frozen/'forecast_config.json').read_bytes()
                if hashlib.sha256(config_bytes).hexdigest() != config_sha:
                    notes[stage] = 'Frozen forecast configuration failed verification.'
                    continue
                config = json.loads(config_bytes)
                forecast_settings = {
                    'run': {key: config.get('run', {}).get(key) for key in ('n_sims', 'random_seed')},
                    'model': {key: config.get('model', {}).get(key)
                              for key in ('race_engine', 'sprint_model', 'grid_sampling_model', 'q_race_time_model')},
                }
            if quote is not None:
                priced_drivers, priced_teams, missing = market_assets(quote, drivers, teams)
                if missing or not _complete_market(priced_drivers, priced_teams, quote):
                    notes[stage] = f'{stage} roster differs from the active market. Refresh prices and forecasts.'
                    continue
        except (OSError, ValueError, AttributeError, KeyError):
            notes[stage] = 'Fantasy projections could not be read.'
            continue
        evidence = {
            'job_id': run['job_id'], 'created_at': run['created_at'],
            'driver_summary_sha256': driver_hash,
            'constructor_summary_sha256': constructor_hash,
            'constructor_source': 'frozen' if frozen_constructors else 'legacy_sidecar',
            'forecast_manifest_sha256': hashlib.sha256(manifest_bytes).hexdigest(),
            'forecast_config_sha256': config_sha, 'forecast_settings': forecast_settings,
            'forecast_cutoff': frozen_context.get('data_cutoff_utc'),
            'session_evidence': frozen_context.get('session_evidence', {}).get('FP1' if stage == 'FIA' else stage),
            'includes_sprint_points': 'avg_sprint_fantasy_points' in drivers,
        }
        if grid is not None:
            evidence.update(sprint_grid=grid, sprint_grid_sha256=grid_hash)
        notes.pop(stage, None)
        if quote is not None:
            if len(priced_drivers) < 5 or len(priced_teams) < 2:
                notes[stage] = 'Forecast has too few priced assets.'
                continue
            evidence.update(drivers=priced_drivers, constructors=priced_teams)
        projections[stage] = evidence
        if draw_files is not None and frozen_constructors and (checksum := manifest['files'].get(FANTASY_DRAWS_FILE)):
            draw_files[stage] = (frozen / FANTASY_DRAWS_FILE, checksum)
            if SEED_FILE in manifest['files']:
                evidence['seed_checks_sha256'] = manifest['files'][SEED_FILE]
    return projections, notes


def _lineup(team):
    return {'assets': [a['code'] for a in team['drivers'] + team['constructors']],
            'boost': team['boost'], 'cost': team['cost'], 'bank_left': team['budget_left'],
            'transfers_in': team['transfers_in'], 'transfers_out': team['transfers_out'],
            'transfer_penalty': team['transfer_penalty']}


def _team_score(lineup, points, multiplier):
    boost = lineup['boost']
    bonus = points[boost] * (multiplier - 1) if boost else 0
    total = sum(points[code] for code in lineup['assets']) + bonus + lineup['transfer_penalty']
    return round(total, 2), round(bonus, 2)


def transfer_comparison(projections, plan, primary, *, rules=None, legacy=False):
    current = plan['current']
    boost = plan['boost']
    rules = rules or FANTASY_SCORING['team']
    multiplier = rules['boost_multiplier'] if boost else 1
    points = {stage: {a['code']: a['points'] for a in data['drivers'] + data['constructors']}
              for stage, data in projections.items()}
    # Only version 3 packets used the intersection to constrain the primary pool.
    eligible = set.intersection(*(set(assets) for assets in points.values())) if legacy else set(points[primary])
    reference = projections[primary]
    driver_codes = {a['code'] for a in reference['drivers']}
    if current and (len(set(current)) != rules['drivers'] + rules['constructors']
                    or len(current) != len(set(current)) or len(set(current) & driver_codes) != rules['drivers']
                    or not set(current).issubset(eligible)):
        raise ValueError('Enter five distinct drivers and two distinct constructors available in the selected forecasts.')
    held_boost = plan['held_boost']
    if held_boost and (held_boost not in current or held_boost not in driver_codes):
        raise ValueError('The current boost must be a driver on your held team.')
    drivers = [a for a in reference['drivers'] if a['code'] in eligible]
    teams = [a for a in reference['constructors'] if a['code'] in eligible]
    free_transfers = plan['free_transfers']
    if free_transfers is None:
        free_transfers = rules['free_transfers']
    options = dict(current=current, budget=None if current else plan['budget'], bank=plan['bank'],
                   free_transfers=free_transfers, boost=boost, include=plan['include'],
                   exclude=plan['exclude'], rules=rules, top=1)
    best, = pick_teams(drivers, teams, **options)
    lineups = {}
    if current:
        # Hold the boost fixed across all forecasts when evaluating Keep.
        boost_code = (held_boost or max(sorted(set(current) & driver_codes), key=points[primary].get)) if boost else None
        price = {a['code']: a['price'] for a in drivers + teams}
        lineups[KEEP] = {'assets': current, 'boost': boost_code, 'cost': round(sum(price[c] for c in current), 2),
                         'bank_left': round(plan['bank'], 2), 'transfer_penalty': 0,
                         'transfers_in': [], 'transfers_out': []}
        if not legacy and boost:
            best_boost = max(sorted(set(current) & driver_codes), key=points[primary].get)
            if best_boost != boost_code:
                lineups[BOOST_ONLY] = {**lineups[KEEP], 'boost': best_boost}
        within_allowance = ([best] if len(best['transfers_in']) <= free_transfers
                            else pick_teams(drivers, teams, **options, max_transfers=free_transfers))
        if within_allowance:
            lineups[FREE] = _lineup(within_allowance[0])
        lineups[PAID_ALLOWED] = _lineup(best)
    else:
        lineups[DRAFT] = _lineup(best)
    for lineup in lineups.values():
        lineup['projected'] = {stage: _team_score(lineup, values, multiplier)[0]
                               for stage, values in points.items() if set(lineup['assets']) <= values.keys()}
        lineup['gain'] = {stage: round(score - lineups[KEEP]['projected'][stage], 2)
                          for stage, score in lineup['projected'].items()
                          if stage in lineups[KEEP]['projected']} if current else {}
    return lineups, multiplier


def _seed_gains(pools, lineups, multiplier):
    """Reprice each primary move against the unchanged team in every independent run."""
    gains = {name: [] for name in lineups if name != KEEP}
    for seed in sorted(pools):
        pool = pools[seed]
        points = {a['code']: a['points'] for a in pool['drivers'] + pool['constructors']}
        held, _ = _team_score(lineups[KEEP], points, multiplier)
        for name, values in gains.items():
            score, _ = _team_score(lineups[name], points, multiplier)
            values.append(round(score - held, 2))
    return gains


def _stability(draw_file, projection, plan, lineups, multiplier):
    """Measure sampling sensitivity, keeping the original decision and Sprint Keep policy."""
    path, checksum = draw_file
    settings = projection.get('forecast_settings') or {}
    seed_hash = projection.get('seed_checks_sha256')
    if seed_hash:
        try:
            pools, count = load_seed_checks(path.with_name(SEED_FILE), seed_hash, projection)
            result = seed_stability(pools, plan)
            if KEEP in lineups:
                result['move_gains'] = _seed_gains(pools, lineups, multiplier)
            result.update(simulations_per_seed=count, seeds=sorted(pools), seed_checks_sha256=seed_hash)
            result['choices'] = {str(seed): choice for seed, choice in result['choices'].items()}
        except (ValueError, KeyError, TypeError, OSError):
            return {'method': 'unavailable', 'review': True}
    else:
        result = batch_stability(path, checksum, projection, plan, n_sims=settings.get('run', {}).get('n_sims'))
        if result is None:
            return None
    optimum = lineups[PAID_ALLOWED if plan['current'] else DRAFT]
    pooled = result['pooled']
    result['matches_primary'] = (sorted(optimum['assets']) == sorted(pooled['assets'])
                                 and optimum['boost'] == pooled['boost'])
    result['review'] = result['review'] or not result['matches_primary']
    return result


def _decision(local, market_workspace, rows, plan, now, *, evidence_files=None):
    event = _weekend(market_workspace, now)
    result = {'weekend': event, 'projections': {}, 'lineups': {}, 'notes': {}}
    if not event or not event['open']:
        return result
    if event['season'] != FANTASY_SCORING['season']:
        result['message'] = f"Waiting for verified {event['season']} Fantasy scoring rules."
        return result
    quotes = [r for r in _week_rows(rows, event) if r['is_active'].lower() in {'true', '1'}
              and r['points_status'] == 'unavailable' and instant(r['captured_at'])
              and instant(r['captured_at']) <= now]
    if not quotes:
        result['message'] = 'Waiting for the official pre-lock market for this weekend.'
        return result
    quote_time = max((r['captured_at'] for r in quotes), key=instant)
    quote = [r for r in quotes if r['captured_at'] == quote_time]
    result['quote_time'] = quote_time
    if (len({r['code'] for r in quote}) != len(quote)
            or len({(r['asset_type'], r['asset_id']) for r in quote}) != len(quote)):
        return {**result, 'message': 'The official market contains ambiguous active asset codes.'}
    if any((number(r['price']) or 0) <= 0 for r in quote):
        return {**result, 'message': 'The official market contains missing or invalid asset prices.'}
    result['quote_valid'] = True
    draw_files = {} if evidence_files is None else evidence_files
    projections, notes = _projections(local, market_workspace, event, quote, now, draw_files=draw_files)
    required = set(plan['current']) | set(plan['include'])
    for stage, data in list(projections.items()):
        available = {a['code'] for a in data['drivers'] + data['constructors']}
        if required - available:
            notes[stage] = 'Missing projections or prices for ' + ', '.join(sorted(required - available)) + '.'
            del projections[stage]
    result.update(projections=projections, notes=notes, quote_time=quote_time)
    if not projections:
        return result
    stages = SPRINT_STAGES if event.get('sprint') else STANDARD_STAGES
    primary = next(stage for stage in reversed(stages) if stage in projections)
    try:
        lineups, multiplier = transfer_comparison(projections, plan, primary)
    except ValueError as exc:
        return {**result, 'message': str(exc)}
    if primary in draw_files:
        stability = _stability(draw_files[primary], projections[primary], plan, lineups, multiplier)
        if stability:
            result['stability'] = stability
    if KEEP in lineups and primary in draw_files:
        settings = projections[primary]['forecast_settings'] or {}
        paired = compare_with_keep(*draw_files[primary], projections[primary], lineups, multiplier,
                                   n_sims=settings.get('run', {}).get('n_sims'))
        if paired is not None:
            result['keep_comparison'] = paired
    result.update(lineups=lineups, primary_stage=primary, multiplier=multiplier, plan=plan,
                  selected_action=selected_action(plan, event.get('sprint')),
                  rules_season=event['season'], team_rules=FANTASY_SCORING['team'], quote=[
        {key: row[key] for key in ('asset_id', 'asset_type', 'code', 'price', 'source_url')} for row in quote])
    return result


def _score(decision, rows, now):
    event = decision['weekend']
    lock = instant(event['lock'])
    if not lock or now < lock:
        return {}
    by_id = {(r['asset_type'], r['asset_id']): number(r['actual_points']) for r in _week_rows(rows, event)
             if r['points_status'] == 'completed' and (stamp := instant(r['captured_at'])) and lock <= stamp <= now}
    points = {r['code']: by_id.get((r['asset_type'], r['asset_id'])) for r in decision['quote']}
    return review_lineups(decision['lineups'], points, decision['multiplier'])


def review_lineups(lineups, points, multiplier):
    if any(points.get(code) is None for lineup in lineups.values() for code in lineup['assets']):
        return {}
    scores = {}
    for name, lineup in lineups.items():
        total, bonus = _team_score(lineup, points, multiplier)
        scores[name] = {'points': total, 'boost_points': bonus, 'transfer_penalty': lineup['transfer_penalty']}
    if KEEP in scores:
        keep = scores[KEEP]
        for name, row in scores.items():
            lineup = lineups[name]
            row['gain'] = round(row['points'] - keep['points'], 2)
            row['asset_delta'] = round(sum(points[c] for c in lineup['assets'])
                                       - sum(points[c] for c in lineups[KEEP]['assets']), 2)
            row['boost_delta'] = round(row['boost_points'] - keep['boost_points'], 2)
    if 'FP3' in scores and 'FP2' in scores:
        scores['FP3']['vs_fp2'] = round(scores['FP3']['points'] - scores['FP2']['points'], 2)
    return scores


def _archived_review(workspace):
    reports = (Path(workspace) / 'outputs/fantasy_backtest').glob('*/report.json')
    for path in sorted(reports, reverse=True):
        try:
            report = json.loads(path.read_text(encoding='utf-8'))
            if report.get('schema_version') != 5:
                continue
            records = [row for row in report['final_prelock']['records'] if row.get('transfer_decision')]
            if not records:
                continue
            record = max(records, key=lambda row: (row['year'], row['round']))
            return {key: record[key] for key in ('event', 'year', 'stage', 'lock', 'decision_at',
                                                 'quote', 'transfer_decision')}
        except (OSError, ValueError, TypeError, KeyError):
            continue
    return None


def season_evidence(*workspaces):
    candidates = []
    for workspace in dict.fromkeys(Path(root).resolve() for root in workspaces):
        paths = (workspace / 'outputs/fantasy_season_scorecard').glob('*/report.json')
        for path in sorted(paths, reverse=True):
            try:
                report = json.loads(path.read_text(encoding='utf-8'))
                checked_at = instant(report['checked_at'])
                if report.get('schema_version') not in (1, 2) or not checked_at or not report['weekends']:
                    continue
                fields = ('round', 'event', 'format', 'cutoff', 'market_status', 'forecast_status',
                          'results_status', 'eligible_stages', 'late_stages', 'issues', 'decisions')
                weekends = [{key: week[key] for key in fields} | {
                    'primary_stage': week.get('primary_stage'), 'reference_status': week.get('reference_status', {}),
                    'quote_time': week.get('quote', {}).get('captured_at'),
                    'late_quote_time': week.get('late_quote', {}).get('captured_at'),
                } for week in report['weekends']]
                payload = {'year': report['year'], 'cutoff_minutes': report['cutoff_minutes'],
                           'weekends': weekends, 'checked_at': report['checked_at']}
                candidates.append((checked_at, payload))
                break
            except (AttributeError, OSError, ValueError, TypeError, KeyError):
                continue
    return max(candidates, key=lambda item: item[0])[1] if candidates else None


def _readiness(data, plan, saved_team, now):
    event = data['weekend']
    quote = instant(data.get('quote_time'))
    current = plan['current']
    team_fields = ('current', 'bank', 'free_transfers', 'held_boost')
    team_saved = saved_team and all(plan.get(field) == saved_team['plan'].get(field) for field in team_fields)
    return {
        'deadline': 'missing' if not event else 'open' if event['open'] else 'locked',
        'rules': 'verified' if event and event['season'] == FANTASY_SCORING['season'] else 'pending',
        'prices': ('missing' if not quote else 'invalid' if not data.get('quote_valid') else
                   'stale' if now - quote >= MARKET_REFRESH_INTERVAL else 'fresh'),
        'forecast': ('waiting' if not data['projections'] else
                     'ready' if {'SQ', 'FIA', 'FP3'} & data['projections'].keys() else 'fallback'),
        'team': 'draft' if not current else 'saved' if team_saved else 'entered',
        'can_save': bool(data['lineups']),
    }


def _packet_digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode()).hexdigest()


def replay_decision(path):
    """Verify the packet and recompute its lineups using only the saved inputs."""
    packet = json.loads(Path(path).read_text(encoding='utf-8'))
    if packet.get('version') not in (3, 4):
        raise ValueError('This decision predates the self-contained package format.')
    checksum = packet.pop('packet_sha256', None)
    if checksum != _packet_digest(packet):
        raise ValueError('The Fantasy decision package changed.')
    event = packet['weekend']
    lock, saved, quote = (instant(value) for value in (event['lock'], packet['saved_at'], packet['quote_time']))
    primary = packet['primary_stage']
    projections = packet['projections']
    stages = SPRINT_STAGES if event.get('sprint') else STANDARD_STAGES
    if (not all((lock, saved, quote)) or not quote <= saved < lock or primary not in stages
            or set(projections) - set(stages) or packet['rules_season'] != event['season']
            or any(not (stamp := instant(item.get('created_at'))) or stamp > saved
                   or item.get('session_evidence') != 'completed_session_data'
                   or (event.get('sprint') and not item.get('includes_sprint_points'))
                   for item in projections.values())):
        raise ValueError('The Fantasy decision contains inconsistent timing or season evidence.')
    if sq := projections.get('SQ'):
        grid = sq.get('sprint_grid', {})
        completed, cutoff = (instant(grid.get(key)) for key in
                             ('classification_completed_at_utc', 'feature_cutoff_utc'))
        if (grid.get('source') != SQ_GRID_SOURCE or grid.get('requested_session') != 'SQ'
                or grid.get('grand_prix_session') != 'FP1' or not sq.get('sprint_grid_sha256')
                or not completed or not cutoff or not completed <= cutoff <= instant(sq['created_at'])
                or not complete_sprint_grid(grid.get('positions'), [asset['code'] for asset in sq['drivers']])):
            raise ValueError('The Fantasy decision contains inconsistent Sprint grid evidence.')
    if fia := projections.get('FIA'):
        grid = fia.get('sprint_grid', {})
        cutoff = instant(fia.get('forecast_cutoff'))
        if (not cutoff or cutoff > instant(fia['created_at']) or not fia.get('sprint_grid_sha256')
                or instant(grid.get('feature_cutoff_utc')) != cutoff
                or not valid_fia_sprint_evidence(grid, [asset['code'] for asset in fia['drivers']], cutoff, lock)):
            raise ValueError('The Fantasy decision contains inconsistent FIA Sprint grid evidence.')
    legacy = packet['version'] == 3
    if not legacy:
        market = packet.get('market_capture', {})
        if 'requested_at' in market or 'received_at' in market:
            requested = instant(market.get('requested_at'))
            received = instant(market.get('received_at'))
            if (not requested or not received or not requested <= received <= quote
                    or instant(market.get('captured_at')) != quote):
                raise ValueError('The saved market timeline is invalid.')
        action = selected_action(packet['plan'], event.get('sprint'))
        if packet.get('selected_action') != action or primary != next(s for s in reversed(stages) if s in projections):
            raise ValueError('The saved action or forecast priority changed.')
        for pool in projections.values():
            cutoff = instant(pool.get('forecast_cutoff'))
            if (not cutoff or cutoff > instant(pool['created_at'])
                    or not _complete_market(pool['drivers'], pool['constructors'], packet['quote'])):
                raise ValueError('Invalid forecast timing or market coverage.')
    lineups, multiplier = transfer_comparison(projections, packet['plan'], primary,
                                              rules=packet['team_rules'], legacy=legacy)
    if lineups != packet['lineups'] or multiplier != packet['multiplier']:
        raise ValueError('The current optimiser did not reproduce the saved decision.')
    return {'weekend': event, 'saved_at': packet['saved_at'], 'quote_time': packet['quote_time'],
            'primary_stage': primary, 'selected_action': packet.get('selected_action'),
            'packet_sha256': checksum, 'lineups': lineups,
            'stability': packet.get('stability'),
            **({'keep_comparison': packet['keep_comparison']} if 'keep_comparison' in packet else {})}


def _save_comparison(path, data, saved_at):
    archive = path.parent
    archive.mkdir(parents=True, exist_ok=True)
    # Publish atomically with a write-once name. Concurrent retries cannot replace the first file.
    with TemporaryDirectory(dir=archive) as directory:
        temporary = Path(directory) / 'decision.json'
        packet = {**data, 'saved_at': saved_at.isoformat(), 'version': 4}
        packet['deadline_checked_at'] = saved_at.isoformat()
        packet['packet_sha256'] = _packet_digest(packet)
        temporary.write_text(json.dumps(packet, indent=2, allow_nan=False), encoding='utf-8')
        try:
            if os.name == 'nt':
                os.rename(temporary, path)  # Windows rename fails if the destination exists.
            else:
                os.link(temporary, path)
        except FileExistsError:
            return 'already_saved'
    return 'saved'


def comparison(local, market_workspace, plan, save_token=None, *, now=None, require_fresh=False, save_by=None):
    now = now or utc_now()
    archive = Path(local) / 'outputs/fantasy_decisions'
    rows, market_index, _ = history(market_workspace)
    data = _decision(local, market_workspace, rows, plan, now)
    starting = _starting_snapshots(local, data['weekend'], now)
    saved_team = starting.get(plan.get('team_slot'))
    readiness = _readiness(data, plan, saved_team, now)
    quoted_at = instant(data.get('quote_time'))
    expires_at = quoted_at + MARKET_REFRESH_INTERVAL if quoted_at else None
    if require_fresh and readiness['prices'] != 'fresh':
        readiness['can_save'] = False
    token = None
    if data['lineups']:
        event = data['weekend']
        capture_key = f"official_{event['season']}_{event['round']}"
        market = market_index.get('captures', {}).get(capture_key, {})
        if instant(market.get('captured_at')) == instant(data.get('quote_time')):
            data['market_capture'] = {key: market[key] for key in ('captured_at', 'source_url', 'rows_sha256',
                                                                     'schedule_sha256', 'requested_at', 'received_at')
                                      if key in market}
        data['starting_team'] = {'status': readiness['team'],
                                 'saved_at': saved_team['saved_at'] if readiness['team'] == 'saved' else None}
        # A new summary of the same frozen draws must not create another decision file.
        token_data = data
        if paired := data.get('keep_comparison'):
            token_data = {**data, 'keep_comparison': {key: value for key, value in paired.items()
                                                     if key != 'outcomes'}}
        token = _packet_digest(token_data)
    save_status = None
    if save_token is not None:
        if not re.fullmatch(r'[0-9a-f]{64}', save_token):
            raise ValueError('Refresh the comparison before saving.')
        path = archive / f'comparison-{save_token}.json'
        if path.is_file():
            previous = json.loads(path.read_text(encoding='utf-8'))
            if previous.get('version') in (3, 4) and previous.pop('packet_sha256', None) != _packet_digest(previous):
                raise ValueError('The Fantasy decision package changed.')
            if previous['plan'] != plan:
                raise ValueError('The comparison changed. Refresh before saving.')
            save_status = 'already_saved'
        else:
            if not token or save_token != token:
                raise ValueError('The comparison changed or team lock passed. Refresh before saving.')
            if require_fresh:
                # Optimisation can outlast a market refresh or a save from another window.
                latest_rows, latest_index, _ = history(market_workspace)
                if (latest_index.get('captures', {}).get(capture_key, {}) != market
                        or _week_rows(latest_rows, event) != _week_rows(rows, event)):
                    raise ValueError('The market changed. Refresh before saving.')
                latest_team = _starting_snapshots(local, event, utc_now()).get(plan.get('team_slot'))
                if latest_team != saved_team:
                    raise ValueError('The starting team changed. Refresh before saving.')
            saved_at = utc_now()
            if saved_at >= instant(data['weekend']['lock']) or _weekend(market_workspace, saved_at) != data['weekend']:
                raise ValueError('The Fantasy deadline changed or team lock passed. Refresh before saving.')
            if save_by is not None and saved_at > save_by:
                save_status = 'missed_cutoff'
            elif require_fresh and (not readiness['can_save'] or not quoted_at <= saved_at < expires_at):
                readiness.update(can_save=False, prices='stale')
                save_status = 'stale_prices'
            else:
                save_status = _save_comparison(path, {**data, 'readiness': readiness,
                                                     'team_slot': plan.get('team_slot')}, saved_at)
    saved = []
    for path in archive.glob('*.json'):
        try:
            record = json.loads(path.read_text(encoding='utf-8'))
            if record.get('version') in (3, 4) and record.pop('packet_sha256', None) != _packet_digest(record):
                continue
            if not instant(record['saved_at']):
                continue
            saved.append({'weekend': record['weekend'], 'saved_at': record['saved_at'],
                          'team_slot': record.get('team_slot'), 'team_name': record.get('team_name'),
                          'primary_stage': record.get('primary_stage'),
                          'selected_action': record.get('selected_action'),
                          'keep_comparison': record.get('keep_comparison'),
                          'stability': record.get('stability'),
                          'lineups': record['lineups'], 'actual': _score(record, rows, now)})
        except (OSError, ValueError, TypeError, KeyError):
            continue
    saved.sort(key=lambda record: instant(record['saved_at']), reverse=True)
    return {**data, 'readiness': readiness, 'save_status': save_status, 'save_token': token,
            'quote_expires_at': expires_at.isoformat() if expires_at else None,
            'saved': saved[:8], 'archived_review': _archived_review(market_workspace)}


def capture_saved_teams(local, market_workspace, *, save=False, now=None):
    """Check or capture saved starting teams using the same rules as the Workbench."""
    now = now or utc_now()
    event = _weekend(market_workspace, now)
    result = {'weekend': event, 'teams': {}}
    if not event or not event['open']:
        return result
    for slot, snapshot in _starting_snapshots(local, event, now).items():
        plan = {**snapshot['plan'], 'team_slot': slot}
        data = comparison(local, market_workspace, plan, now=now)
        if data['weekend'] != event:
            result['teams'][slot] = {'save_status': 'changed', 'message': 'The Fantasy weekend changed.'}
            continue
        readiness = data['readiness']
        status = {'readiness': readiness, 'primary_stage': data.get('primary_stage'),
                  'quote_time': data.get('quote_time'), 'save_status': None}
        if save and readiness['can_save'] and readiness['prices'] == 'fresh':
            try:
                capture = comparison(local, market_workspace, plan, data['save_token'], require_fresh=True)
                status['save_status'] = capture['save_status']
            except ValueError as exc:
                status['save_status'] = 'changed'
                status['message'] = str(exc)
        result['teams'][slot] = status
    return result


def _team_card(slot, snapshot, data):
    """Summarise one saved team's best move against Keep for the side-by-side columns."""
    plan = snapshot['plan']
    card = {'slot': slot, 'name': snapshot.get('name', ''), 'saved_at': snapshot['saved_at'],
            'held': plan['current'], 'held_boost': plan.get('held_boost'), 'bank': plan.get('bank'),
            'free_transfers': plan.get('free_transfers'), 'readiness': data.get('readiness'),
            'quote_time': data.get('quote_time'), 'message': data.get('message'), 'options': []}
    primary = data.get('primary_stage')
    lineups = data.get('lineups') or {}
    if not primary or KEEP not in lineups:
        return card
    outcomes = (data.get('keep_comparison') or {}).get('outcomes') or {}
    for name, lineup in lineups.items():
        outcome = outcomes.get(name) or {}
        card['options'].append({
            'name': name, 'assets': lineup['assets'], 'boost': lineup['boost'],
            'transfers_in': lineup['transfers_in'], 'transfers_out': lineup['transfers_out'],
            'transfer_penalty': lineup['transfer_penalty'], 'bank_left': lineup.get('bank_left'),
            'projected': lineup['projected'].get(primary), 'gain': lineup['gain'].get(primary),
            'win': outcome.get('win'), 'p10': outcome.get('p10'), 'p90': outcome.get('p90')})
    # The suggestion is the highest projected option; Keep wins ties so no move is made for nothing.
    best = max(card['options'], key=lambda option: (option['projected'] or float('-inf'), option['name'] == KEEP))
    selected = data.get('selected_action')
    sprint_keep = selected == KEEP and bool((data.get('weekend') or {}).get('sprint'))
    if sprint_keep:
        # The live policy holds every team on a Sprint weekend, and T3 freezes Keep.
        # Suggesting a transfer here would send T3's game team away from its own record.
        best = next(option for option in card['options'] if option['name'] == KEEP)
    card.update(primary_stage=primary, suggested=best['name'], selected_action=selected, sprint_keep=sprint_keep)
    return card


def teams_overview(local, market_workspace, *, now=None):
    """Every team slot's move against Keep for this weekend, for the side-by-side view."""
    now = now or utc_now()
    event = _weekend(market_workspace, now)
    snapshots = _starting_snapshots(local, event, now)
    teams = []
    for slot in TEAM_SLOTS:
        snapshot = snapshots.get(slot)
        if not snapshot:
            teams.append({'slot': slot, 'saved_at': None, 'options': []})
            continue
        try:
            data = comparison(local, market_workspace, {**snapshot['plan'], 'team_slot': slot}, now=now)
        except ValueError as exc:
            data = {'message': str(exc)}
        teams.append(_team_card(slot, snapshot, data))
    return {'weekend': event, 'teams': teams}


def _previous_tool_pick(local, event):
    """The tool team's frozen pick from the latest earlier weekend, verified from its packet."""
    best = None
    for receipt in (Path(local) / 'outputs/fantasy_decisions/deadlines').glob(f'*/{TOOL_SLOT}.json'):
        try:
            record = json.loads(receipt.read_text(encoding='utf-8'))
            if Path(record['file']).name != record['file'] or record.get('team_slot') != TOOL_SLOT:
                continue
            path = Path(local) / 'outputs/fantasy_decisions' / record['file']
            replay = replay_decision(path)
            if replay['packet_sha256'] != record['packet_sha256']:
                continue
            replay['free_transfers'] = json.loads(path.read_text(encoding='utf-8'))['plan'].get('free_transfers')
            week = replay['weekend']
            key = (week['season'], week['round'])
            if key < (event['season'], event['round']) and (best is None or key > best[0]):
                best = (key, replay)
        except (OSError, ValueError, TypeError, KeyError):
            continue
    return best[1] if best else None


def _earlier_tool_start(local, event):
    """Whether T3 was saved as a starting team for an earlier weekend."""
    for path in (Path(local) / 'outputs/fantasy_decisions').glob('*.json'):
        try:
            record = json.loads(path.read_text(encoding='utf-8'))
            week = record['weekend']
            if (record.get('record_type') == 'starting_team' and record.get('team_slot') == TOOL_SLOT
                    and (week['season'], week['round']) < (event['season'], event['round'])):
                return True
        except (OSError, ValueError, TypeError, KeyError):
            continue
    return False


def roll_tool_team(local, market_workspace, *, now=None):
    """Start the tool team from last weekend's frozen pick once this weekend's market is quoted.

    Kyle saves T3 by hand once. After that every weekend carries the selected
    lineup, its bank and the carried free transfers forward without input.
    """
    now = now or utc_now()
    event = _weekend(market_workspace, now)
    if not event or not event['open']:
        return {'status': 'no_open_weekend'}
    if TOOL_SLOT in _starting_snapshots(local, event, now):
        return {'status': 'already_saved'}
    previous = _previous_tool_pick(local, event)
    if not previous:
        if _earlier_tool_start(local, event):
            # T3 ran before but last weekend's pick was never frozen, for example
            # when no deadline check ran in the final window. Say so instead of
            # letting T3 drop out of the weekend without a word.
            return {'status': 'needs_review', 'requires_review': True,
                    'message': 'T3 has no frozen pick from an earlier weekend. Save T3 by hand.'}
        return {'status': 'no_previous_pick'}
    lineup = previous['lineups'][previous['selected_action']]
    rules = FANTASY_SCORING['team']
    moves = len(lineup['transfers_in'])
    free = previous.get('free_transfers')
    # Unused free transfers carry over, at most one, as in the season planner.
    held_free = free if free is not None else rules['free_transfers']
    next_free = rules['free_transfers'] + min(1, max(0, held_free - moves))
    market = starting_team(local, market_workspace)
    if not market['assets']:
        return {'status': 'waiting_for_market'}
    active = {a['code'] for a in market['assets'] if a['active'] and a['asset_type'] == 'driver'}
    boost = lineup['boost'] if lineup['boost'] in active else next(
        (code for code in lineup['assets'] if code in active), None)
    plan = {'current': lineup['assets'], 'held_boost': boost, 'bank': lineup.get('bank_left') or 0,
            'free_transfers': next_free, 'budget': None, 'include': [], 'exclude': [], 'boost': True}
    try:
        starting_team(local, market_workspace, TOOL_SLOT, plan, event)
    except ValueError as exc:
        return {'status': 'needs_review', 'requires_review': True, 'message': str(exc)}
    return {'status': 'rolled', 'from_round': previous['weekend']['round'], 'assets': lineup['assets'],
            'boost': boost, 'free_transfers': next_free}


def market_board(local, market_workspace, *, now=None):
    """Every priced asset with expected points, a P10-P90 range and the estimated next price."""
    import numpy as np
    from src.fantasy_prices import projected_prices

    now = now or utc_now()
    event = _weekend(market_workspace, now)
    result = {'weekend': event, 'rows': []}
    if not event or not event['open']:
        return result
    rows, _, _ = history(market_workspace)
    quotes = [r for r in _week_rows(rows, event) if str(r['is_active']).lower() in {'true', '1'}
              and r['points_status'] == 'unavailable' and instant(r['captured_at'])
              and instant(r['captured_at']) <= now]
    if not quotes:
        result['message'] = 'Waiting for the official pre-lock market for this weekend.'
        return result
    quote_time = max((r['captured_at'] for r in quotes), key=instant)
    quote = [r for r in quotes if r['captured_at'] == quote_time]
    draw_files = {}
    try:
        projections, _ = _projections(local, market_workspace, event, quote, now, draw_files=draw_files)
    except (OSError, ValueError, KeyError):
        projections = {}
    stages = SPRINT_STAGES if event.get('sprint') else STANDARD_STAGES
    primary = next((stage for stage in reversed(stages) if stage in projections), None)
    points, ranges = {}, {}
    if primary:
        pool = projections[primary]
        points = {a['code']: a['points'] for a in pool['drivers'] + pool['constructors']}
        if primary in draw_files:
            path, checksum = draw_files[primary]
            try:
                raw = path.read_bytes()
                if hashlib.sha256(raw).hexdigest() == checksum:
                    with np.load(BytesIO(raw), allow_pickle=False) as record:
                        names = {a['code']: a['code'] for a in pool['drivers']}
                        names.update({a['team']: a['code'] for a in pool['constructors'] if 'team' in a})
                        for key, values in (('drivers', 'driver_points'), ('constructors', 'constructor_points')):
                            for name, draws in zip(record[key], record[values]):
                                if str(name) in names:
                                    p10, p90 = np.quantile(draws, [0.1, 0.9]).tolist()
                                    ranges[names[str(name)]] = [round(p10, 1), round(p90, 1)]
            except (OSError, ValueError, KeyError):
                ranges = {}
    # Price model: same walk-forward fit as the season planner, from completed rounds this season.
    season, rnd = event['season'], event['round']
    past = []
    for row in rows:
        try:
            y, r = int(row['season']), int(row['round'])
            price, actual = number(row['price']), number(row['actual_points'])
        except (KeyError, TypeError, ValueError):
            continue
        if (row['source'] == 'f1fantasytools' and row['points_status'] == 'completed' and y == season
                and r < rnd and actual is not None and (price or 0) > 0
                and instant(row['captured_at']) and instant(row['captured_at']) <= now
                and (row['asset_type'] != 'driver' or row['is_active'] == 'true')):
            past.append({'season': y, 'round': r, 'asset_id': row['code'], 'code': row['code'],
                         'asset_type': row['asset_type'], 'price': price, 'actual_points': actual})
    current = [{'season': season, 'round': rnd, 'asset_id': r['code'], 'code': r['code'],
                'asset_type': r['asset_type'], 'price': number(r['price'])} for r in quote]
    seen = set()
    past = [a for a in sorted(past, key=lambda a: (a['round'], a['code']))
            if (key := (a['round'], a['asset_type'], a['code'])) not in seen and not seen.add(key)]
    try:
        next_prices = projected_prices(current, past, 1)
    except ValueError:
        next_prices = {}
    held = {}
    for slot, snapshot in _starting_snapshots(local, event, now).items():
        for code in snapshot['plan']['current']:
            held.setdefault(code, []).append(slot)
    for row in sorted(quote, key=lambda r: (r['asset_type'] != 'driver', -(points.get(r['code']) or 0))):
        price = number(row['price'])
        estimate = next_prices.get(row['code'])
        change = None if estimate is None or estimate == price else round(estimate - price, 2)
        xpts = points.get(row['code'])
        result['rows'].append({
            'code': row['code'], 'name': row.get('name') or row['code'], 'asset_type': row['asset_type'],
            'price': price, 'points': None if xpts is None else round(xpts, 1),
            'value': None if xpts is None or not price else round(xpts / price, 2),
            'range': ranges.get(row['code']), 'next_price': estimate, 'price_change': change,
            'held_by': held.get(row['code'], [])})
    result.update(stage=primary, quote_time=quote_time, price_model='walk-forward' if past else None)
    return result
