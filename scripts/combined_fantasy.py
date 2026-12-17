"""Evaluate the combined pre-lock candidates on a fixed set of reconstructed Fantasy decisions."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

import fastf1
import pandas as pd

from scripts.combined_prelock import classification, forecast
from scripts.expanded_history import (
    add_simulated_fantasy_points, add_sprints, constructor_fantasy_summary, digest, eligible_market,
    expected_pit_stop_points, fantasy_scoring_for_season, held_plan, load_archive, market_assets,
    prior_pass_model, read_market, review_lineups, session, simulate_races, simulate_sprints,
    sprint_qualifying_grid, transfer_comparison,
)
from scripts.transfer_thresholds import load_runs
from src.app_services.fantasy_decisions import DRAFT, FREE, KEEP, PAID_ALLOWED

SEEDS = (42, 123, 777)
DRAWS = 2000
POLICIES = (KEEP, FREE, PAID_ALLOWED, DRAFT)


def decide(pool, plan, stage, rules, quote):
    draft = dict(plan, current=[], held_boost='', budget=rules['budget'], bank=0)
    picks, multiplier = transfer_comparison({stage: pool}, plan, stage, rules=rules)
    fresh, _ = transfer_comparison({stage: pool}, draft, stage, rules=rules)
    picks.update(fresh)
    actual = {r['code']: r['actual_points'] for r in quote}
    scores = review_lineups(picks, actual, multiplier)
    for name in POLICIES:
        pick = picks[name]
        yield dict(policy=name, assets=sorted(pick['assets']), boost=pick['boost'],
                   moves=len(pick['transfers_in']), projected=pick['projected'][stage],
                   net=scores[name]['points'], penalty=pick['transfer_penalty'],
                   vs_keep=scores[name]['gain'] if name != DRAFT else None)


def simulate(frame, arm, options, seed, sprint, sq, pit, rules, quote):
    _, _, draws = simulate_races(frame, DRAWS, seed, retirement_classification=classification(arm), **options)
    if sprint:
        draws = add_sprints(draws, simulate_sprints(frame, DRAWS, seed, sprint_grid=sq, **options))
    scored = add_simulated_fantasy_points(draws, rules)
    summary = scored.groupby(['Driver', 'Team'], as_index=False).fantasy_points.mean().rename(
        columns={'fantasy_points': 'avg_fantasy_points'})
    teams = constructor_fantasy_summary(scored, rules, pit)
    drivers, constructors, missing = market_assets(quote, summary, teams)
    if missing or {a['code'] for a in drivers + constructors} != {r['code'] for r in quote}:
        raise ValueError('Incomplete market projection')
    return dict(drivers=drivers, constructors=constructors)


def initialize(workspace):
    global archive, sessions, markets
    fastf1.Cache.offline_mode(True)
    archive = load_archive(workspace, range(2022, 2027))[:3]
    sessions = {}
    for path in (workspace / 'data/historical_library').glob('*/detailed/*/session.json'):
        info = json.loads(path.read_text(encoding='utf8'))
        key = info['year'], info['round'], info['session']
        if key in sessions:
            raise ValueError('Duplicate session')
        sessions[key] = path
    markets = {year: read_market(Path.cwd(), year) for year in range(2023, 2027)}


def weekend(item):
    races, venues, files = archive
    year, rnd, name = item['year'], item['round'], item['event']
    payload, market, _ = markets[year]
    rules = dict(fantasy_scoring_for_season(year), estimated_overtakes=prior_pass_model(markets[year-1][0], year-1))
    plan = held_plan(market, rnd, rules['team'])
    stage = item['stage']
    sprint = item['format'] == 'Sprint'
    practice = 'FP1' if sprint else stage
    cutoff = pd.Timestamp(item['cutoff_proxy'])
    sources = {}
    current, timing = session(sessions[year,rnd,practice], name, cutoff, sources)
    quote = eligible_market(current, market[rnd])
    sq = None
    if stage == 'SQ':
        qualifying, status = session(sessions[year,rnd,'SQ'], name, cutoff, sources)
        if status != 'timed':
            raise ValueError('Unverified Sprint grid timing')
        sq, _ = sprint_qualifying_grid(qualifying, current.results.Abbreviation.tolist(), cutoff)
    prior = [race for race in races if race.key < (year, rnd)][-30:]
    if (plan != item['held'] or timing != item['timing']
            or [list(r.key) for r in prior[-5:]] != item['pace_history']):
        raise ValueError('Decision context changed')
    arms, options = forecast(current, prior, venues, dict(year=year, round=rnd, event=name, session=practice))
    pit = expected_pit_stop_points(payload, year, dict(zip(arms['control'].Driver, arms['control'].Team)),
                                   before_round=rnd)
    rows = []
    for seed in SEEDS:
        for arm, frame in arms.items():
            pool = simulate(frame, arm, options, seed, sprint, sq, pit, rules, quote)
            rows.extend(dict(year=year, round=rnd, event=name, stage=stage, timing=timing,
                             format=item['format'], seed=seed, arm=arm, **decision)
                        for decision in decide(pool, plan, stage, rules['team'], quote))
    print(year, rnd, 'scored', flush=True)
    return rows, sources, {f['path']:f['sha256'] for f in files}, {y:v[2] for y,v in markets.items()}


def run(workspace, output, workers):
    cohort, _, hashes = load_runs(Path('outputs/expanded_history'))
    records, sources = [], {}
    with ProcessPoolExecutor(workers, initializer=initialize, initargs=(workspace,)) as pool:
        for rows, tables, files, quotes in pool.map(weekend, cohort):
            records.extend(rows)
            sources.update(tables)
    output.mkdir(parents=True, exist_ok=False)
    pd.DataFrame(records).to_csv(output/'decisions.csv', index=False)
    protocol = dict(activated=False, draws=DRAWS, seeds=SEEDS, cohort=hashes, market=quotes,
                    sources={**files, **sources}, script=digest(Path(__file__)))
    (output/'protocol.json').write_text(json.dumps(protocol, indent=2), encoding='utf8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--workers', type=int, default=6)
    args = parser.parse_args()
    run(args.workspace, args.output, args.workers)