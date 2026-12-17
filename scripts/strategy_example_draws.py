"""Rebuild aligned driver and No Negative evidence for the portable example."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from scripts import combined_fantasy as sim
from src.app_services.fantasy_strategy import EXAMPLE
from src.fantasy import add_constructor_fantasy_points
from src.fantasy_draws import category_means


def build(workspace):
    sample = json.loads(EXAMPLE.read_text())
    week = sample['weeks'][0]
    year, rnd, name = sample['season'], week['round'], week['event']
    cohort, _, _ = sim.load_runs(Path('outputs/expanded_history'))
    item = next(a for a in cohort if (a['year'], a['round']) == (year, rnd))
    if item['format'] != 'Standard' or item['timing'] != 'timed':
        raise ValueError('Requires a timed standard example')
    sim.initialize(workspace)
    races, venues, _ = sim.archive
    stage = item['stage']
    current, _ = sim.session(sim.sessions[year, rnd, stage], name, pd.Timestamp(item['cutoff_proxy']), {})
    prior = [race for race in races if race.key < (year, rnd)][-30:]
    arms, options = sim.forecast(current, prior, venues, dict(year=year, round=rnd, event=name, session=stage))
    frame = arms['combined']
    rules = dict(sim.fantasy_scoring_for_season(year),
                 estimated_overtakes=sim.prior_pass_model(sim.markets[year-1][0], year-1))
    payload, market, _ = sim.markets[year]
    pit = sim.expected_pit_stop_points(payload, year, dict(zip(frame.Driver, frame.Team)), before_round=rnd)
    batches = []
    for i, seed in enumerate(sim.SEEDS):
        _, _, draws = sim.simulate_races(frame, sim.DRAWS, seed,
                                          retirement_classification=sim.classification('combined'), **options)
        scored = sim.add_simulated_fantasy_points(draws, rules)
        scored['sim_id'] += i * sim.DRAWS
        batches.append(scored)
    scored = pd.concat(batches, ignore_index=True)
    teams = add_constructor_fantasy_points(scored, rules, pit)
    drivers = scored.pivot(index='Driver', columns='sim_id', values='fantasy_points')
    summary = scored.groupby(['Driver','Team'], as_index=False).fantasy_points.mean().rename(
        columns={'fantasy_points':'avg_fantasy_points'})
    _, constructors, missing = sim.market_assets(sim.eligible_market(current, market[rnd]), summary,
                                                 sim.constructor_fantasy_summary(scored, rules, pit))
    if missing:
        raise ValueError('Missing example assets')
    expected = {a['code']:a['points'] for a in week['drivers'] + week['constructors']}
    for a in constructors:
        np.testing.assert_allclose(expected[a['code']], a['points'])
    for code, values in drivers.iterrows():
        np.testing.assert_allclose(expected[code], values.mean())
    dm, tm = category_means(scored, teams)
    clipped = dm.to_dict()
    clipped.update({a['code']:tm[a['team']] for a in constructors})
    with EXAMPLE.with_suffix('.npz').open('xb') as f:
        np.savez_compressed(f, drivers=drivers.index.to_numpy(dtype=str), points=drivers.to_numpy(dtype=float),
                            codes=np.array(sorted(clipped)), clipped=np.array([clipped[c] for c in sorted(clipped)]))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, required=True)
    build(parser.parse_args().workspace)
