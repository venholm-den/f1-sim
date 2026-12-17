"""Read-only three-week planning from verified local Workbench forecasts."""
import hashlib
from io import BytesIO
import json
from pathlib import Path
from statistics import mean
from zipfile import BadZipFile

import numpy as np

from src.app_services.fantasy_decisions import _decision
from src.fantasy_chip_strategy import chip_strategy
from src.fantasy_draws import _asset_draws
from src.fantasy_market import (MARKET_REFRESH_INTERVAL, archive_root, history, instant,
                                number, official_weekends, utc_now)
from src.fantasy_prices import projected_prices
from src.fantasy_rolling import plan_rolling
from src.fantasy_season_policy import CHIPS

EXAMPLE = Path(__file__).resolve().parents[2] / 'portable_app/web/strategy_example.json'


def _evidence(file, projection):
    if not file:
        return None, None
    path, checksum = file
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != checksum:
        raise ValueError('Fantasy draws changed. Refresh the comparison.')
    with np.load(BytesIO(raw), allow_pickle=False) as record:
        points = record['driver_points']
        n = points.shape[1] if points.ndim == 2 else 0
        expected = ((projection.get('forecast_settings') or {}).get('run') or {}).get('n_sims')
        if not n or (expected and n != expected):
            raise ValueError('Incomplete simulation archive.')
        draws = _asset_draws(record['drivers'], points, projection['drivers'], 'code', n)
        if 'driver_no_negative' not in record or 'team_no_negative' not in record:
            return draws, None
        _asset_draws(record['constructors'], record['constructor_points'], projection['constructors'], 'team', n)
        clipped = dict(zip(record['drivers'], record['driver_no_negative'], strict=True))
        teams = dict(zip(record['constructors'], record['team_no_negative'], strict=True))
        clipped.update({a['code']: teams[a['team']] for a in projection['constructors']})
        return draws, clipped


def _outlook(workspace, rows, event, pool, now):
    year, rnd = event['season'], event['round']
    schedule = archive_root(workspace) / 'schedules' / f'{year}.json'
    calendar = official_weekends(json.loads(schedule.read_text(encoding='utf8')))
    races = {}
    for (season, n), sessions in calendar.items():
        if season == year and n >= rnd:
            race = next((s for s in sessions if s['SessionType'] == 'Race'), None)
            if race:
                races[n] = (race['MeetingName'], any(s['SessionType'].startswith('Sprint') for s in sessions))
    if rnd not in races or races[rnd][0] != event['event'] or sorted(races) != list(range(rnd, max(races)+1)):
        raise ValueError('Refresh the Fantasy calendar before planning.')
    past = []
    for a in rows:
        if a['source'] != 'f1fantasytools' or a['points_status'] != 'completed':
            continue
        y, r = int(a['season']), int(a['round'])
        if not (year - 1 <= y and (y, r) < (year, rnd) and instant(a['captured_at'])
                and instant(a['captured_at']) <= now and number(a['actual_points']) is not None
                and (number(a['price']) or 0) > 0):
            continue
        if a['asset_type'] == 'driver' and a['is_active'] != 'true':
            continue
        past.append(dict(a, season=y, round=r, asset_id=a['code'], price=number(a['price']),
                         actual_points=number(a['actual_points']), sprint_points=number(a['sprint_points'])))
    past.sort(key=lambda a: (a['season'], a['round']))
    # Bridge the two vendors' incompatible IDs by market code and asset type.
    quote = [dict(season=year, round=rnd, asset_id=a['code'], code=a['code'], price=a['price'],
                  asset_type=kind[:-1]) for kind in ('drivers', 'constructors') for a in pool[kind]]
    weeks = [dict(event=event['event'], round=rnd, drivers=pool['drivers'], constructors=pool['constructors'])]
    for n in sorted(races)[1:3]:
        name, sprint = races[n]
        week = dict(event=name, round=n, drivers=[], constructors=[])
        prices = projected_prices(quote, past, n - rnd)
        for a in quote:
            old = [h for h in past if (h['asset_type'], h['code']) == (a['asset_type'], a['code'])]
            relevant = [h for h in old if (h['season'] == year and h['round'] >= rnd-3)
                        or (h['season'] == year-1 and h['event'] == name)]
            points = mean([a['price']] + [h['actual_points'] - (h['sprint_points'] or 0) for h in relevant])
            if sprint:
                points += mean([a['price']/4] + [h['sprint_points'] for h in old if h['sprint_points'] is not None][-3:])
            week[a['asset_type'] + 's'].append(dict(code=a['code'], price=prices[a['code']], points=points))
        weeks.append(week)
    return weeks, len(races), bool(past)


def _report(weeks, plan, remaining, used, draws, clipped, confidence):
    args = plan['current'], plan['bank'], plan['free_transfers']
    steps = plan_rolling(weeks, *args, triple_available=False, rounds_left=remaining)['steps']
    chips = chip_strategy(weeks[0], *args, rounds_left=remaining, used=used, draws=draws, clipped=clipped)
    values = [{a['code']: a for a in w['drivers'] + w['constructors']} for w in weeks]
    prices = [dict(code=c, prices=[v[c]['price'] for v in values]) for c in sorted(values[0])]
    prices.sort(key=lambda a: -abs(a['prices'][-1] - a['prices'][0]))
    baseline = chips['baseline']
    alternatives = []
    if plan.get('held_boost') in plan['current']:
        held = sum(values[0][c]['points'] for c in plan['current'] + [plan['held_boost']])
        alternatives.append(dict(name='Keep', points=round(held, 2), boost=plan['held_boost'],
                                 transfers_in=[], transfers_out=[]))
    for label, move, key in [('One week', baseline, 'expected_net'), ('Rolling plan', steps[0], 'expected_points')]:
        alternatives.append(dict(name=label, points=round(move[key], 2), boost=move['boost'],
                                 transfers_in=move['transfers_in'], transfers_out=move['transfers_out']))
    if chips['autopilot_draws']:
        confidence += f" Autopilot uses {chips['autopilot_draws']} aligned draws."
    return dict(ready=True, steps=steps, prices=prices, recommended=chips['recommended'],
                chips=chips['alternatives'], alternatives=alternatives, confidence=confidence)


def strategy(local, workspace, plan, used, mode):
    try:
        if not isinstance(used, list) or len(set(used)) != len(used) or set(used) - set(CHIPS):
            raise ValueError('Check the chip inventory.')
        if mode == 'example':
            sample = json.loads(EXAMPLE.read_text(encoding='utf8'))
            with np.load(EXAMPLE.with_suffix('.npz'), allow_pickle=False) as record:
                draws = _asset_draws(record['drivers'], record['points'], sample['weeks'][0]['drivers'],
                                     'code', record['points'].shape[1])
                clipped = dict(zip(record['codes'], record['clipped'], strict=True))
            result = _report(sample['weeks'], sample['plan'], sample['remaining'], used, draws, clipped,
                             sample['confidence'])
            return dict(result, example=True, season=sample['season'], stage=sample['stage'],
                        message='Historical simulation with a synthetic team. No changes are saved.')
        if mode != 'current':
            raise ValueError('Unknown strategy mode.')
        if not plan['current'] or not plan.get('boost') or not plan.get('held_boost'):
            raise ValueError('Enter a held team with its current double-points driver.')
        if plan.get('include') or plan.get('exclude'):
            raise ValueError('Clear asset locks and exclusions to compare unrestricted plans.')
        now = utc_now()
        rows, _, _ = history(workspace)
        files = {}
        data = _decision(local, workspace, rows, plan, now, evidence_files=files)
        if not data['lineups']:
            raise ValueError(data.get('message') or 'Waiting for an open weekend and a verified practice forecast.')
        event, stage = data['weekend'], data['primary_stage']
        pool = data['projections'][stage]
        weeks, remaining, has_history = _outlook(workspace, rows, event, pool, now)
        draws, clipped = _evidence(files.get(stage), pool)
        check = data.get('stability', {})
        confidence = 'Independent seed checks unavailable.'
        if check.get('method') == 'independent_seeds':
            confidence = (f"One-week optimiser agreement with pooled pick {check['agreement']}/{check['batches']}."
                          + (' Review sampling sensitivity.' if check['review'] else ''))
        confidence += ' Later rounds use estimated form and prices.' if has_history else ' No form history. Later scores use price priors.'
        result = _report(weeks, plan, remaining, used, draws, clipped, confidence)
        now = utc_now()
        if now >= instant(event['lock']) or now - instant(data['quote_time']) >= MARKET_REFRESH_INTERVAL:
            raise ValueError('Deadline passed or market stale. Refresh before planning.')
        return dict(result, example=False, stage=stage, season=event['season'], lock=event['lock'],
                    job_id=pool['job_id'], quote_time=data['quote_time'],
                    quote_expires_at=(instant(data['quote_time']) + MARKET_REFRESH_INTERVAL).isoformat(),
                    message='Sprint default remains Keep.' if event['sprint'] else 'Based on your current frozen forecast.')
    except ValueError as exc:
        return dict(ready=False, message=str(exc))
    except (BadZipFile, OSError, KeyError, TypeError, EOFError):
        return dict(ready=False, message='Incomplete local evidence. Refresh the market and forecast.')
