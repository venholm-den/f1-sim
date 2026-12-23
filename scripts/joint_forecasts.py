"""Pool current-week estimates for later rolling evaluation. No outcomes exported."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
from statistics import mean

import pandas as pd

from scripts import combined_fantasy as sim


def pooled(pools):
    pools = [{k: sorted(rows, key=lambda a: a['code']) for k, rows in pool.items()} for pool in pools]
    result = {}
    for kind in ('drivers', 'constructors'):
        reference = [(a['code'], a['price']) for a in pools[0][kind]]
        if any([(a['code'], a['price']) for a in p[kind]] != reference for p in pools):
            raise ValueError('Market drift across seeds')
        result[kind] = []
        for i, (code, price) in enumerate(reference):
            points = [p[kind][i]['points'] for p in pools]
            result[kind].append(dict(code=code, price=price, points=mean(points), seed_points=points))
    return result


def predict(item):
    races, venues, _ = sim.archive
    year, rnd, name = item['year'], item['round'], item['event']
    payload, market, _ = sim.markets[year]
    rules = dict(sim.fantasy_scoring_for_season(year),
                 estimated_overtakes=sim.prior_pass_model(sim.markets[year-1][0], year-1))
    sprint = item['format'] == 'Sprint'
    stage = 'FP1' if sprint else item['stage']
    cutoff = pd.Timestamp(item['cutoff_proxy'])
    sources = {}
    current, timing = sim.session(sim.sessions[year, rnd, stage], name, cutoff, sources)
    quote = sim.eligible_market(current, market[rnd])
    sq = None
    if item['stage'] == 'SQ':
        qualifying, status = sim.session(sim.sessions[year, rnd, 'SQ'], name, cutoff, sources)
        if status != 'timed':
            raise ValueError('Unverified Sprint grid')
        sq, _ = sim.sprint_qualifying_grid(qualifying, current.results.Abbreviation.tolist(), cutoff)
    prior = [race for race in races if race.key < (year, rnd)][-30:]
    if timing != item['timing'] or [list(r.key) for r in prior[-5:]] != item['pace_history']:
        raise ValueError('Inconsistent history')
    arms, options = sim.forecast(current, prior, venues, dict(year=year, round=rnd, event=name, session=stage))
    pit = sim.expected_pit_stop_points(payload, year, dict(zip(arms['control'].Driver, arms['control'].Team)),
                                       before_round=rnd)
    result = {k: item[k] for k in ('year','round','event','timing','stage','format','cutoff_proxy')}
    for arm in ('control', 'combined'):
        result[arm] = pooled([sim.simulate(arms[arm], arm, options, seed, sprint, sq, pit, rules, quote)
                              for seed in sim.SEEDS])
    print(year, rnd, flush=True)
    return result, sources


def run(workspace, output, workers):
    cohort, _, hashes = sim.load_runs(Path('outputs/expanded_history'))
    reference = json.loads(Path('outputs/combined_fantasy/r1/protocol.json').read_text())
    if reference['cohort'] != {str(k): v for k, v in hashes.items()}:
        raise ValueError('Cohort mismatch')
    forecasts = []
    with ProcessPoolExecutor(workers, initializer=sim.initialize, initargs=(workspace,)) as pool:
        for result, sources in pool.map(predict, cohort):
            if any(reference['sources'].get(str(p)) != v for p, v in sources.items()):
                raise ValueError('Practice archive changed')
            forecasts.append(result)
    output.mkdir(parents=True, exist_ok=False)
    (output/'forecasts.json').write_text(json.dumps(forecasts, allow_nan=False, indent=2), encoding='utf8')
    protocol = dict(activated=False, seeds=sim.SEEDS, draws=sim.DRAWS, cohort=hashes,
                    script=sim.digest(Path(__file__)), forecasts=sim.digest(output/'forecasts.json'))
    (output/'protocol.json').write_text(json.dumps(protocol, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--workers', type=int, default=6)
    args = parser.parse_args()
    run(args.workspace, args.output, args.workers)
