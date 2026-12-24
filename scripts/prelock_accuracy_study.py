"""Offline pre-lock accuracy study: qualifying order, race outcome and Fantasy points.

Replays every 2024-2026 weekend from the practice sessions finished before the
Fantasy lock (FP3/FP2 on standard weekends, FP1 on Sprint weekends, plus
Sprint Qualifying for the 2026-style lock at the Sprint start) and scores
several grid arms against the live control. Nothing is activated.

    python -m scripts.prelock_accuracy_study --workspace <RaceWorkbench> --output <new folder>
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import fastf1
import numpy as np
import pandas as pd

from scripts.expanded_history import session, read_market, load_archive
from scripts.prelock_archive import recent_grid, quali_error
from src.accuracy_benchmark import build_replay_inputs
from src.fantasy import add_simulated_fantasy_points, add_constructor_fantasy_points
from src.fantasy_team import pick_teams
from src.feature_ablation_benchmark import evaluate_with_dnf
from src.practice_grid_blend import apply_blended_grid, one_lap_gaps, qualifying_score
from src.simulate import simulate_races
from src.venues import venue_for_context

SEEDS = (42, 123, 777)
GRID_WEIGHTS = (3.0, 6.0, 9.0, 12.0)


def prior_qualifying(prior):
    rows = []
    for race in prior:
        q = race.sessions.get('Q')
        if q is None:
            continue
        gaps = one_lap_gaps(q.laps)
        if gaps.empty:
            continue
        teams = q.results.set_index('Abbreviation').TeamName
        rows.append((gaps, teams))
    return rows


def arms_for(base, prior, key, practice, sprint):
    teams = dict(zip(base.Driver.astype(str), base.Team.astype(str)))
    history = prior_qualifying(prior)
    arms = {'control': (base, False, {}), 'control_sampled': (base, True, {}),
            'recent_q': (recent_grid(base, prior, key), False, {})}
    for weight in GRID_WEIGHTS:
        arms[f'control_grid{weight:g}'] = (base, False, {'grid_loss_multiplier': weight})
    laps = {k: v.laps for k, v in practice.items()}
    fp = {k: v for k, v in laps.items() if k != 'SQ'}
    blend = apply_blended_grid(base, qualifying_score(base.Driver, teams, fp, history))
    arms['blend'] = (blend, False, {})
    arms['blend_sampled'] = (blend, True, {})
    for weight in GRID_WEIGHTS:
        arms[f'blend_grid{weight:g}'] = (blend, False, {'grid_loss_multiplier': weight})
        arms[f'blend_sampled_grid{weight:g}'] = (blend, True, {'grid_loss_multiplier': weight})
    if sprint and practice.get('SQ') is not None:
        with_sq = apply_blended_grid(base, qualifying_score(base.Driver, teams, laps, history))
        arms['blend_sq'] = (with_sq, False, {})
        arms['blend_sq_sampled'] = (with_sq, True, {})
        for weight in GRID_WEIGHTS:
            arms[f'blend_sq_grid{weight:g}'] = (with_sq, False, {'grid_loss_multiplier': weight})
    return arms


def gp_points(market, year, rnd):
    """Official-scale GP points (Sprint points removed) per driver and constructor code."""
    rows = market[(market.season == year) & (market['round'] == rnd)].copy()
    rows['gp'] = rows.actual_points - rows.sprint_points.fillna(0)
    return rows


def fantasy_scores(raw_by_seed, base, market_rows, year, sink=None):
    drivers_points, teams_points = [], []
    for raw in raw_by_seed:
        scored = add_simulated_fantasy_points(raw)
        drivers_points.append(scored.groupby('Driver').fantasy_points.mean())
        teams_points.append(add_constructor_fantasy_points(scored).groupby('Team').constructor_fantasy_points.mean())
    xd = pd.concat(drivers_points, axis=1).mean(axis=1)
    xt = pd.concat(teams_points, axis=1).mean(axis=1)
    drv = market_rows[market_rows.asset_type == 'driver']
    con = market_rows[market_rows.asset_type == 'constructor']
    team_code = {}
    for row in base.itertuples():
        match = drv[drv.code == row.Driver]
        if len(match):
            team_code.setdefault(row.Team, match.team.iloc[-1])
    # A driver listed twice after a mid-season swap: keep the row for his current team.
    drv = drv.assign(team_name=drv.team).drop_duplicates('code', keep='last')
    actual_d = drv.set_index('code').gp
    actual_c = con.set_index('code').gp
    joined_d = pd.DataFrame({'x': xd, 'a': actual_d.reindex(xd.index)}).dropna()
    if sink is not None:
        grid = base.set_index('Driver').grid_position
        sink.extend(dict(driver=d, xpts=r.x, actual=r.a, price=float(drv.set_index('code').price.get(d, np.nan)),
                         grid=float(grid.get(d, np.nan))) for d, r in joined_d.iterrows())
    xc = pd.Series({team_code.get(t): v for t, v in xt.items() if team_code.get(t)})
    joined_c = pd.DataFrame({'x': xc, 'a': actual_c.reindex(xc.index)}).dropna()
    out = dict(fantasy_driver_mae=float((joined_d.x - joined_d.a).abs().mean()),
               fantasy_driver_spearman=float(joined_d.x.corr(joined_d.a, method='spearman')),
               fantasy_constructor_mae=float((joined_c.x - joined_c.a).abs().mean()) if len(joined_c) else None)
    prices_d = drv.set_index('code').price
    prices_c = con.set_index('code').price
    da = [dict(code=c, team='', price=float(prices_d[c]), points=float(v)) for c, v in joined_d.x.items()
          if c in prices_d and pd.notna(prices_d[c])]
    ca = [dict(code=c, team='', price=float(prices_c[c]), points=float(v)) for c, v in joined_c.x.items()
          if c in prices_c and pd.notna(prices_c[c])]
    if len(da) >= 5 and len(ca) >= 2:
        team = pick_teams(da, ca, budget=100.0, top=1)[0]
        got = sum(actual_d[d['code']] * (2 if d['boosted'] else 1) for d in team['drivers'])
        got += sum(actual_c[c['code']] for c in team['constructors'])
        out['lineup_actual'] = float(got)
        out['lineup_expected'] = float(team['expected_points'])
        out['lineup'] = ' '.join([d['code'] + ('*' if d['boosted'] else '') for d in team['drivers']]
                                 + [c['code'] for c in team['constructors']])
        # Hindsight best under the same rules, for regret.
        hd = [dict(a, points=float(actual_d[a['code']])) for a in da]
        hc = [dict(a, points=float(actual_c[a['code']])) for a in ca]
        out['lineup_best'] = float(pick_teams(hd, hc, budget=100.0, top=1)[0]['expected_points'])
    return out


def run(workspace, output, simulations, years, only=None):
    fastf1.Cache.offline_mode(True)
    races, venues, files, failures, audit = load_archive(workspace, range(2022, 2027))
    lookup = {race.key: race for race in races}
    sources = {row['path']: row['sha256'] for row in files}
    practice_paths = {}
    for path in (workspace/'data/historical_library').glob('*/detailed/*/session.json'):
        info = json.loads(path.read_text(encoding='utf8'))
        practice_paths[info['year'], info['round'], info['session']] = path
    market = pd.read_csv(Path('data/fantasy_market/weekly_history.csv'))
    market = market[market.source == 'f1fantasytools']
    rows, skips, driver_rows = [], [], []
    for year in years:
        payload, _, _ = read_market(Path.cwd(), year)
        for event in payload['races']:
            rnd, name, sprint = int(event['roundNumber']), event['name'], bool(event['sprint'])
            identity = dict(year=year, round=rnd, event=name, format='Sprint' if sprint else 'Standard')
            try:
                race = lookup[year, rnd]
                if race.event != name:
                    raise ValueError('Event mismatch')
                cutoff = pd.Timestamp(event['start_times']['sprint' if sprint else 'qualifying']) - pd.Timedelta(minutes=15)
                stages = ['FP1', 'SQ'] if sprint else ['FP1', 'FP2', 'FP3']
                practice = {}
                for stage in stages:
                    if (year, rnd, stage) in practice_paths:
                        try:
                            practice[stage], _ = session(practice_paths[year, rnd, stage], name, cutoff, sources)
                        except (KeyError, ValueError):
                            pass
                latest = next((s for s in (['FP1'] if sprint else ['FP3', 'FP2']) if s in practice), None)
                if latest is None:
                    raise ValueError('No eligible practice session')
                prior = [r for r in races if r.key < race.key][-30:]
                meta = dict(year=year, round=rnd, event=name, session=latest)
                meta['venue'] = venue_for_context(meta, session=practice[latest])
                base, track, weather = build_replay_inputs(practice[latest], prior, metadata=meta, n_baseline_races=5)
                options = dict(overtaking_difficulty=track['overtaking_difficulty'], weather_modifiers=weather)
                actual = race.sessions['R'].results
                if sorted(actual.Position) != list(range(1, len(actual)+1)):
                    raise ValueError('Race classification incomplete')
                market_rows = gp_points(market, year, rnd)
                for arm, (frame, sampled, extra) in arms_for(base, prior, (year, rnd), practice, sprint).items():
                    if only and arm not in only:
                        continue
                    q_mae = quali_error(frame, race.sessions.get('Q'))
                    raws, metrics = [], []
                    for seed in SEEDS:
                        summary, _, raw = simulate_races(frame, simulations, seed, sample_estimated_grid=sampled, **options, **extra)
                        m, _ = evaluate_with_dnf(summary, actual)
                        metrics.append(m)
                        raws.append(raw)
                    mean = pd.DataFrame(metrics).mean(numeric_only=True).to_dict()
                    sink = []
                    fantasy = fantasy_scores(raws, frame, market_rows, year, sink) if len(market_rows) else {}
                    driver_rows.extend(dict(**identity, arm=arm, **r) for r in sink)
                    rows.append(dict(**identity, stage=latest, arm=arm, q_mae=q_mae, **mean, **fantasy))
                print(year, rnd, 'scored', flush=True)
            except (KeyError, ValueError) as exc:
                skips.append(dict(**identity, reason=str(exc)))
                print(year, rnd, 'skipped', exc, flush=True)
    output.mkdir(parents=True, exist_ok=False)
    frame = pd.DataFrame(rows)
    frame.to_csv(output/'events.csv', index=False)
    pd.DataFrame(driver_rows).to_csv(output/'drivers.csv', index=False)
    metrics = ['q_mae', 'finish_mae', 'loss', 'win_brier', 'podium_brier', 'top10_brier', 'dnf_brier',
               'fantasy_driver_mae', 'fantasy_driver_spearman', 'fantasy_constructor_mae',
               'lineup_actual', 'lineup_best']
    for name, keys in [('summary', ['format', 'arm']), ('annual', ['format', 'year', 'arm'])]:
        group = frame.groupby(keys)
        table = group[[m for m in metrics if m in frame]].mean()
        table['races'] = group.size()
        table.to_csv(output/(name + '.csv'))
    (output/'protocol.json').write_text(json.dumps(dict(activated=False, simulations=simulations, seeds=SEEDS,
                                                        skipped=skips, archive_failures=failures), indent=2), encoding='utf8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--simulations', type=int, default=1000)
    parser.add_argument('--years', type=int, nargs='+', default=[2024, 2025, 2026])
    parser.add_argument('--arms', nargs='+', help='Run only these arms.')
    args = parser.parse_args()
    run(args.workspace, args.output, args.simulations, args.years, args.arms)
