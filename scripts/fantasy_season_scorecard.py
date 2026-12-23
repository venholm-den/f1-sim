"""Audit archived Fantasy inputs and replay eligible decisions at a shared pre-lock cutoff."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from html import escape
import json
from pathlib import Path
from statistics import mean

import pandas as pd

from scripts.fp3_fantasy_shadow import _lock
from scripts.prelock_fantasy_backtest import (FINAL_DECISION_LEAD, active, actual_points, boxbox_at,
                                           capture, capture_index, held_plan, key, read, recent_form, timestamp)
from src.app_services.automation_feed import forecast_feed
from src.app_services.beta import digest
from src.app_services.fantasy_decisions import (CONSTRUCTOR_SUMMARY, DRAFT, KEEP, PAID_ALLOWED, SPRINT_STAGES,
                                               STANDARD_STAGES, TEAM_SLOTS, _projections, review_lineups, selected_action,
                                               replay_decision, transfer_comparison)
from src.fantasy_market import (MARKET_REFRESH_INTERVAL, archive_root, number, official_weekends, utc_now)
from src.model_config import fantasy_scoring_for_season


def _reference_projection(pool, values):
    return {kind: [{**asset, 'points': values[asset['code']]} for asset in pool[kind]]
            for kind in ('drivers', 'constructors')}


def _score_lineups(projections, primary, plan, actual, rules, references):
    lineups, multiplier = transfer_comparison(projections, plan, primary, rules=rules)
    for name, values in references.items():
        if values is None:
            continue
        reference = _reference_projection(projections[primary], values)
        options, _ = transfer_comparison({name: reference}, plan, name, rules=rules)
        lineups[name] = options[PAID_ALLOWED if plan['current'] else DRAFT]
    return lineups, review_lineups(lineups, actual, multiplier)


def _boost_check(lineup, pool, recent_points, actual, multiplier):
    if not lineup['boost'] or recent_points is None or multiplier == 1:
        return None
    drivers = sorted(asset['code'] for asset in pool['drivers'] if asset['code'] in lineup['assets'])
    chosen = lineup['boost']
    reference = max(drivers, key=recent_points.__getitem__)
    bonus = multiplier - 1
    return {'workbench_driver': chosen, 'recent_form_driver': reference,
            'workbench_bonus': round(actual[chosen] * bonus, 2),
            'recent_form_bonus': round(actual[reference] * bonus, 2),
            'boost_delta': round((actual[chosen] - actual[reference]) * bonus, 2)}


def _compare_practice_stages(projections, plan, actual, rules, fp3, fp3_score):
    if not {'FP2', 'FP3'}.issubset(projections):
        return None
    option = PAID_ALLOWED if plan['current'] else DRAFT
    fp2_options, multiplier = transfer_comparison(projections, plan, 'FP2', rules=rules)
    fp2 = fp2_options[option]
    fp2_score = review_lineups({option: fp2}, actual, multiplier)[option]
    return {
        'fp2': {**fp2_score, 'assets': fp2['assets'], 'boost': fp2['boost']},
        'fp3': {**fp3_score, 'assets': fp3['assets'], 'boost': fp3['boost']},
        'net_delta': round(fp3_score['points'] - fp2_score['points'], 2),
        'asset_changed': set(fp3['assets']) != set(fp2['assets']),
        'boost_changed': fp3['boost'] != fp2['boost'],
    }


def _saved_recommendations(root, record, official, cutoff):
    """Score verified decisions at their actual save time, separate from the common-cutoff replay."""
    saved = []
    for path in sorted((root / 'outputs/fantasy_decisions').glob('comparison-*.json')):
        try:
            packet = read(path)
            event = packet['weekend']
            if (packet.get('version') != 4 or event.get('round') != record['round']
                    or event.get('season') != record['year'] or event.get('event') != record['event']):
                continue
            replay = replay_decision(path)
            if timestamp(event['lock']) != timestamp(record['lock']):
                raise ValueError('The saved game deadline differs from the archived schedule.')
            points = {r['code']: official.get(key(r)) for r in packet['quote']}
            scores = review_lineups(replay['lineups'], points, packet['multiplier'])
            action = replay['selected_action']
            if action not in scores:
                raise ValueError('Missing official points for the saved comparison.')
            stamp = timestamp(replay['saved_at'])
            saved.append({'slot': packet.get('team_slot'), 'saved_at': replay['saved_at'],
                          'primary_stage': replay['primary_stage'], 'selected_action': action,
                          'points': scores[action]['points'], 'vs_keep': scores[action].get('gain'),
                          'by_cutoff': stamp <= cutoff,
                          'fresh_quote': stamp - timestamp(replay['quote_time']) < MARKET_REFRESH_INTERVAL,
                          'packet_sha256': replay['packet_sha256']})
        except (AttributeError, OSError, KeyError, TypeError, ValueError) as exc:
            record['issues'].append(f'Could not verify saved decision {path.name}: {exc}')
    return saved


def _audit_weekend(root, teams_root, archive, index, runs, context, sessions, race, now, rules):
    year, round_number, event = context['year'], context['round'], context['event']
    sprint = any(row['SessionType'] in {'Sprint', 'Sprint Qualifying', 'Sprint Shootout'} for row in sessions)
    stages = SPRINT_STAGES if sprint else STANDARD_STAGES
    record = {**context, 'format': 'Sprint' if sprint else 'Standard',
              'lock': None, 'cutoff': None, 'forecast_status': 'missing',
              'market_status': 'missing', 'results_status': 'missing', 'saved_slots': [],
              'eligible_stages': [], 'available_stages': [], 'late_stages': [], 'all_prelock_stages': [], 'issues': [],
              'decisions': [], 'reference_status': {}}
    try:
        lock = _lock(root, context)
        cutoff = lock - FINAL_DECISION_LEAD
        race_start = timestamp(race['SessionStartDateISO8601'])
        if lock >= race_start:
            raise ValueError('The Fantasy lock is at or after the race start.')
    except (KeyError, TypeError, ValueError) as exc:
        record['issues'].append(f'Invalid archived schedule: {exc}')
        return record
    record.update(lock=lock.isoformat(), cutoff=cutoff.isoformat())
    if cutoff >= now:
        record['issues'].append('Decision cutoff is in the future.')
        return record
    candidates = index.get(round_number, [])
    try:
        rows, quote_source = capture(archive, (entry for entry in candidates if entry[0] <= cutoff),
                                     status='unavailable', year=year, round_number=round_number, event=event)
        quote = [row for row in rows if active(row)]
        codes = {row['code'] for row in quote}
        if (not quote or len(codes) != len(quote) or len({key(row) for row in quote}) != len(quote)
                or any((number(row['price']) or 0) <= 0 for row in quote)):
            raise ValueError('The pre-lock quote has an invalid or ambiguous active roster.')
        record['quote'] = quote_source
        record['market_status'] = ('stale' if cutoff - timestamp(quote_source['captured_at']) >= MARKET_REFRESH_INTERVAL
                                   else 'ready')
    except (OSError, KeyError, TypeError, ValueError) as exc:
        quote, codes = [], set()
        detail = str(exc)
        record['issues'].append('No official price quote was archived by the cutoff.'
                                if detail.startswith('No unavailable official Fantasy capture') else detail)
        try:
            _, late_quote = capture(archive, (entry for entry in reversed(candidates) if cutoff < entry[0] <= now),
                                    status='unavailable', year=year, round_number=round_number, event=event)
            record['late_quote'] = late_quote
        except (OSError, KeyError, TypeError, ValueError):
            pass

    try:
        rows, result_source = capture(archive, (entry for entry in candidates if race_start < entry[0] <= now),
                                      status='completed', year=year, round_number=round_number, event=event)
        official = actual_points(rows)
        if not official:
            raise ValueError('Completed official scores contain no scorable assets.')
        record['results'] = result_source
        record['saved_recommendations'] = _saved_recommendations(teams_root, record, official, cutoff)
        record['results_status'] = 'available'
        if quote:
            actual = {row['code']: official[key(row)] for row in quote if key(row) in official}
            record['results_status'] = 'ready' if set(actual) == codes else 'partial'
            if record['results_status'] == 'partial':
                record['issues'].append('Completed scores missing for ' + ', '.join(sorted(codes - actual.keys())) + '.')
    except (OSError, KeyError, TypeError, ValueError) as exc:
        detail = str(exc)
        record['issues'].append('No completed official scores were archived after the race.'
                                if detail.startswith('No completed official Fantasy capture') else detail)

    plans = {slot: item for slot in TEAM_SLOTS if (item := held_plan(teams_root, context, lock, cutoff, team_slot=slot))}
    record['saved_slots'] = list(plans)
    if record['market_status'] == 'stale':
        record['issues'].append('Stale quote. Historical diagnostic only, excluded from paired summaries.')
    for slot, (_, path, _) in plans.items():
        if 'input_source' in read(path):
            record['issues'].append(f'{slot} is a legacy saved starting lineup, not proof of entry.')
    record['all_prelock_stages'] = sorted({run['context']['session'] for run in runs
                                           if timestamp(run['created_at']) <= cutoff})
    practice = [run for run in runs if run['context']['session'] in stages]
    record['available_stages'] = [stage for stage in stages if any(
        run['context']['session'] == stage and timestamp(run['created_at']) <= cutoff for run in practice)]
    record['late_stages'] = [stage for stage in stages if any(
        run['context']['session'] == stage and timestamp(run['created_at']) > cutoff for run in practice)]
    if not record['available_stages']:
        record['issues'].append(f'No {" or ".join(stages)} forecast was archived by the cutoff.')
    else:
        # The existing producer keeps constructor projections in the source sidecar.
        # Its recorded filesystem write must also precede the decision cutoff.
        timely = []
        sidecar_issues = []
        for entry in practice:
            if timestamp(entry['created_at']) > cutoff:
                continue
            stage = entry['context']['session']
            frozen = Path(entry['frozen_dir']) if 'frozen_dir' in entry else None
            manifest = frozen / 'manifest.json' if frozen else None
            sidecar = Path(entry['output_dir']) / CONSTRUCTOR_SUMMARY
            if ((manifest and manifest.is_file() and CONSTRUCTOR_SUMMARY in read(manifest)['files'])
                    or (sidecar.is_file() and datetime.fromtimestamp(sidecar.stat().st_mtime, timezone.utc) <= cutoff)):
                timely.append(entry)
                continue
            sidecar_issues.append(f'{stage}: Missing or late constructor projections.')
            if sprint:
                summary = Path(entry['frozen_dir']) / 'simulation_summary.csv'
                if summary.is_file() and 'avg_sprint_fantasy_points' not in pd.read_csv(summary, nrows=0):
                    sidecar_issues.append(f'{stage}: Archived driver forecast lacks Sprint points.')
        projections, notes = _projections(root, root, {**context, 'season': year, 'sprint': sprint,
                                                       'lock': lock.isoformat()}, quote or None, cutoff, runs=timely)
        complete = {}
        if quote:
            for stage, pool in projections.items():
                projected_codes = [asset['code'] for asset in pool['drivers'] + pool['constructors']]
                if len(projected_codes) == len(codes) and set(projected_codes) == codes:
                    complete[stage] = pool
                else:
                    notes[stage] = 'The forecast does not cover the complete active market.'
        record['forecast_notes'] = notes
        record['eligible_stages'] = [stage for stage in stages if stage in complete]
        record['forecast_status'] = ('waiting for market' if not quote and projections else
                                     'ready' if complete and quote else 'ineligible')
        if not quote and projections:
            record['forecast_without_market'] = projections
        if not complete:
            record['issues'].extend(f'{stage}: {reason}' for stage, reason in notes.items())
            record['issues'].extend(dict.fromkeys(sidecar_issues))
            if not projections or quote:
                record['issues'].append('No confirmed forecast and constructor sidecar can be scored at this cutoff.')

    if record['forecast_status'] != 'ready':
        return record
    primary = record['eligible_stages'][-1]
    record['primary_stage'] = primary
    record['forecast'] = {stage: {k: value for k, value in pool.items() if k not in ('drivers', 'constructors')}
                          for stage, pool in complete.items()}
    if record['results_status'] != 'ready':
        return record
    references = {}
    try:
        tables, sources = recent_form(archive, index, year, round_number, cutoff)
        form = {row['code']: mean(table[key(row)] for table in tables if key(row) in table)
                for row in quote if any(key(row) in table for table in tables)}
        if set(form) != codes:
            raise ValueError('Recent form does not cover the entire pre-lock roster.')
        references['Recent form'] = form
        record['reference_status']['Recent form'] = {'status': 'paired', 'captures': sources}
    except (ValueError, OSError, KeyError, TypeError) as exc:
        record['reference_status']['Recent form'] = {'status': 'unavailable', 'reason': str(exc)}
    if sprint:
        record['reference_status']['BoxBox'] = {'status': 'unavailable', 'reason': 'The BoxBox archive supports standard weekends.'}
    else:
        references['BoxBox'], record['reference_status']['BoxBox'] = boxbox_at(root, quote, year, round_number, cutoff, lock)
    draft = {'current': [], 'bank': 0, 'free_transfers': 0, 'held_boost': '',
             'budget': rules['budget'], 'boost': True, 'include': [], 'exclude': []}
    for slot, entry in (plans or {None: None}).items():
        plan = entry[2] if entry else draft
        try:
            lineups, scores = _score_lineups(complete, primary, plan, actual, rules, references)
            option = selected_action(plan, sprint)
            selected = lineups[option]
            stage_comparison = _compare_practice_stages(complete, plan, actual, rules, selected, scores[option])
        except (ValueError, KeyError, TypeError) as exc:
            record['issues'].append(f'{slot or "Fresh draft"}: {exc}')
            continue
        record['decisions'].append({'mode': 'Held team' if slot else 'Fresh draft', 'slot': slot,
                                    'held_plan_sha256': digest(entry[1]) if entry else None,
                                    'selected_action': option, 'lineups': lineups, 'scores': scores,
                                    'practice_comparison': stage_comparison,
                                    'same_lineup_boost': _boost_check(selected, complete[primary],
                                                                     references.get('Recent form'), actual,
                                                                     rules['boost_multiplier'])})
    return record


def _paired(weekends):
    pairs = defaultdict(list)
    for weekend in weekends:
        if weekend.get('market_status') == 'stale':
            continue
        for decision in weekend['decisions']:
            scores = decision['scores']
            primary = decision['selected_action']
            for name in (KEEP, 'Recent form', 'BoxBox'):
                if name == primary or name not in scores:
                    continue
                challenger, reference = scores[primary], scores[name]
                net_delta = round(challenger['points'] - reference['points'], 2)
                boost_delta = round(challenger['boost_points'] - reference['boost_points'], 2)
                penalty_delta = round(challenger['transfer_penalty'] - reference['transfer_penalty'], 2)
                pairs[weekend['format'], decision['mode'], decision['slot'] or '', name].append({
                    'round': weekend['round'], 'event': weekend['event'],
                    'net_delta': net_delta, 'boost_delta': boost_delta, 'penalty_delta': penalty_delta,
                    'asset_delta': round(net_delta - boost_delta - penalty_delta, 2),
                })
    return [{'format': fmt, 'mode': mode, 'slot': slot, 'reference': reference,
             'paired_races': len(rows), 'mean_net_delta': round(mean(row['net_delta'] for row in rows), 2),
             'mean_boost_delta': round(mean(row['boost_delta'] for row in rows), 2),
             'races': rows} for (fmt, mode, slot, reference), rows in sorted(pairs.items())]


def _practice_pairs(weekends):
    groups = defaultdict(list)
    for weekend in weekends:
        if weekend.get('market_status') == 'stale':
            continue
        for decision in weekend['decisions']:
            comparison = decision.get('practice_comparison')
            if comparison:
                groups[decision['mode'], decision['slot'] or ''].append({
                    'round': weekend['round'], 'event': weekend['event'], **comparison,
                })
    return [{'mode': mode, 'slot': slot, 'paired_races': len(rows),
             'changed_picks': sum(row['asset_changed'] or row['boost_changed'] for row in rows),
             'mean_net_delta': round(mean(row['net_delta'] for row in rows), 2), 'races': rows}
            for (mode, slot), rows in sorted(groups.items())]


def scorecard(root, output, year, *, teams_root=None, now=None):
    scoring = fantasy_scoring_for_season(year)
    if year != scoring.get('season'):
        raise ValueError(f'Verified Fantasy scoring rules are unavailable for {year}.')
    now = now or utc_now()
    archive = archive_root(root)
    schedule = archive / 'schedules' / f'{year}.json'
    index = capture_index(archive, year)
    forecasts = defaultdict(list)
    for run in forecast_feed(root, str(root))['runs']:
        context = run['context']
        if context['year'] == year and run['category'] == 'prospective':
            forecasts[context['event']].append(run)
    weekends = []
    rules = scoring['team']
    for (season, round_number), sessions in sorted(official_weekends(read(schedule)).items()):
        race = next((row for row in sessions if row['SessionType'] == 'Race'), None)
        if season != year or not race:
            continue
        event = race['MeetingName']
        context = {'year': year, 'round': round_number, 'event': event}
        weekends.append(_audit_weekend(root, teams_root or root, archive, index, forecasts[event],
                                       context, sessions, race, now, rules))
    coverage = [{'round': row['round'], 'event': row['event'], 'format': row['format'],
                 'cutoff': row['cutoff'], 'prices': row['market_status'], 'forecast': row['forecast_status'],
                 'stage': row.get('primary_stage', ''), 'present_by_cutoff': ', '.join(row['available_stages']),
                 'all_pre_lock_stages': ', '.join(row['all_prelock_stages']),
                 'first_late_quote': row.get('late_quote', {}).get('captured_at', ''),
                 'late_stages': ', '.join(row['late_stages']), 'saved_team': ', '.join(row['saved_slots']),
                 'results': row['results_status'], 'scored_decisions': len(row['decisions']),
                 'issues': ' '.join(row['issues'])} for row in weekends]
    totals = Counter((row['format'], decision['mode']) for row in weekends for decision in row['decisions'])
    summary = [{'format': fmt, 'weekends': sum(row['format'] == fmt for row in weekends),
                'scored_weekends': sum(row['format'] == fmt and bool(row['decisions']) for row in weekends),
                'held_decisions': totals[fmt, 'Held team'], 'fresh_drafts': totals[fmt, 'Fresh draft']}
               for fmt in ('Standard', 'Sprint')]
    report = {'schema_version': 2, 'year': year, 'checked_at': now.isoformat(), 'schedule_sha256': digest(schedule),
              'cutoff_minutes': int(FINAL_DECISION_LEAD.total_seconds() / 60),
              'coverage_summary': summary, 'paired': _paired(weekends), 'practice_pairs': _practice_pairs(weekends),
              'weekends': weekends}
    output.mkdir(parents=True, exist_ok=False)
    (output / 'report.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    pd.DataFrame(coverage).to_csv(output / 'coverage.csv', index=False)
    _write_html(output / 'report.html', report, coverage)
    return report


def _write_html(path, report, coverage):
    def table(rows):
        return pd.DataFrame(rows).rename(columns=lambda name: name.replace('_', ' ').title()).to_html(index=False)

    counts = table(report['coverage_summary'])
    pairs = table([{k: v for k, v in row.items() if k != 'races'} for row in report['paired']])
    results = table([{'event': week['event'], 'mode': decision['mode'], 'slot': decision['slot'] or '',
                      'option': name, 'selected': name == decision['selected_action'], 'net_points': row['points'], 'vs_keep': row.get('gain'),
                      'boost_points': row['boost_points'], 'penalty': row['transfer_penalty']}
                     for week in report['weekends'] for decision in week['decisions']
                     for name, row in decision['scores'].items()])
    saved = [{'event': week['event'], **item} for week in report['weekends']
             for item in week.get('saved_recommendations', [])]
    captures = table(saved) if saved else '<p>No verified recommendations with completed scores.</p>'
    coverage_table = table(coverage)
    boost_checks = [{'event': week['event'], 'format': week['format'], 'mode': decision['mode'],
                     'slot': decision['slot'] or '', **decision['same_lineup_boost']}
                    for week in report['weekends'] for decision in week['decisions'] if decision['same_lineup_boost']]
    boosts = table(boost_checks) if boost_checks else '<p>No paired boost choices were available.</p>'
    practice = table([{'event': row['event'], 'mode': group['mode'], 'slot': group['slot'],
                       'fp2_net_points': row['fp2']['points'], 'fp3_net_points': row['fp3']['points'],
                       'fp3_minus_fp2': row['net_delta'], 'assets_changed': row['asset_changed'],
                       'boost_changed': row['boost_changed']}
                      for group in report['practice_pairs'] for row in group['races']]) if report['practice_pairs'] else (
                          '<p>No decisions had both practice forecasts available at the cutoff.</p>')
    year = escape(str(report['year']))
    path.write_text(f'''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{year} Fantasy scorecard</title>
<style>body{{background:#f4f6fa;color:#141e30;font:16px system-ui;margin:3vw}}
h1{{font-size:2.2rem}} h2{{margin-top:2rem}} .table{{overflow:auto}}
table{{border-collapse:collapse;background:white;min-width:100%;font-size:.88rem}}
th,td{{text-align:left;border-bottom:1px solid #d7dfec;padding:.55rem .65rem}}
th{{background:#192e50;color:white}} tr:nth-child(even){{background:#f0f4fb}}
a{{color:#174783}} p{{max-width:82ch;line-height:1.55}}</style>
<main><h1>{year} Fantasy season scorecard</h1>
<p>The replay compares archived inputs at {report['cutoff_minutes']} minutes before team lock.
Fresh drafts use the starting budget. A saved team supplies its actual budget, transfers and boost.
Stale quotes remain visible for diagnostics and are excluded from paired summaries.</p>
<p>The replay checks frozen projections against their manifest. Legacy constructor projections
use the forecast's companion file and must have a local write time before the cutoff.
These are historical replays with locally recorded times.</p>
<p><a href="coverage.csv">Coverage CSV</a> · <a href="report.json">Evidence and lineups</a></p>
<h2>Season coverage</h2><div class="table">{counts}</div>
<h2>Paired results</h2><p>Net points difference for the selected action. Held Sprint teams default to Keep.
Held standard teams allow paid transfers. Drafts start with the season budget. Each comparison uses only races with that reference available.</p>
<div class="table">{pairs}</div>
<h2>Saved recommendations</h2>
<p>Each packet uses the action and inputs saved at that time. This does not confirm submission.
The paired summaries use the separate common-cutoff replay.</p><div class="table">{captures}</div>
<h2>Replayed lineup scores</h2><div class="table">{results}</div>
<h2>FP2 and FP3 decisions</h2>
<p>Each forecast picks a lineup independently using the same market quote, starting team and cutoff.
The points include boost and transfer penalties.</p><div class="table">{practice}</div>
<h2>Boost choice on the same lineup</h2>
<p>The recent-form pick is restricted to the drivers in the Workbench lineup.</p><div class="table">{boosts}</div>
<h2>Weekend coverage and exclusions</h2><div class="table">{coverage_table}</div></main></html>''', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--year', type=int, default=2026)
    parser.add_argument('--workspace', type=Path, default=Path.cwd())
    parser.add_argument('--teams-workspace', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    now = utc_now()
    output = args.output or args.workspace / 'outputs/fantasy_season_scorecard' / now.strftime('%Y%m%dT%H%M%S%fZ')
    report = scorecard(args.workspace.resolve(), output, args.year, teams_root=args.teams_workspace, now=now)
    print(json.dumps({'output': str(output), 'coverage': report['coverage_summary'], 'paired': report['paired']}, indent=2))


if __name__ == '__main__':
    main()
