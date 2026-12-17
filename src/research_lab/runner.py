"""Run one paired scenario in a process with a coordinator-enforced timeout."""

from copy import deepcopy
from pathlib import Path
import sys

import numpy as np

from src.model_config import SIMULATION_PARAMETERS
from src.simulate import simulate_races

from .schemas import DriverResult, ExperimentProposal, ExperimentResult, SimulationRun
from .snapshots import inspect_snapshot, load_simulation_inputs


def run_scenario(forecast: Path, proposal: ExperimentProposal) -> ExperimentResult:
    snapshot = inspect_snapshot(forecast)
    if snapshot.snapshot_id != proposal.snapshot_id:
        raise ValueError('Experiment snapshot ID differs from the frozen manifest.')
    features, inputs = load_simulation_inputs(forecast, snapshot)

    variant_inputs = deepcopy(inputs)
    overrides = variant_inputs.get('parameter_overrides') or {}
    weight = inputs.get('grid_loss_multiplier')
    if weight is None:
        weight = overrides.get('grid_loss_multiplier', SIMULATION_PARAMETERS['grid_loss_multiplier'])
    weight = float(weight)
    if not 0 < weight <= 50:
        raise ValueError('Grid sensitivity requires a positive baseline multiplier within the engine range.')
    variant_weight = weight * (1 - proposal.variant.reduction_fraction)
    if 'grid_loss_multiplier' in overrides:
        overrides['grid_loss_multiplier'] = variant_weight
    else:
        variant_inputs['grid_loss_multiplier'] = variant_weight

    runs = []
    n_sims = proposal.budget.simulations_per_arm_seed
    position_columns = [f'P{position}' for position in range(1, len(snapshot.roster) + 1)]
    for seed in proposal.seeds:
        for arm, kwargs, multiplier in (('baseline', inputs, weight), ('variant', variant_inputs, variant_weight)):
            summary, positions, _ = simulate_races(features, n_sims=n_sims, seed=seed, **kwargs)
            summary = summary.set_index('Driver').sort_index()
            positions = positions.set_index('Driver').sort_index()
            if tuple(summary.index) != snapshot.roster or tuple(positions.index) != snapshot.roster:
                raise ValueError('Simulation output roster differs from the frozen roster.')
            if not summary.grid_loss_multiplier.eq(multiplier).all():
                raise ValueError('Engine did not apply the requested grid-loss multiplier.')
            probabilities = positions[position_columns].to_numpy()
            if not np.allclose(probabilities.sum(axis=0), 1, atol=1e-10, rtol=0) or not np.allclose(
                probabilities.sum(axis=1), 1, atol=1e-10, rtol=0
            ):
                raise ValueError('Position probabilities do not cover the full field.')
            drivers = tuple(
                DriverResult(
                    driver=driver, expected_finish=row.avg_finish, win_probability=row.win_chance,
                    podium_probability=row.podium_chance, top10_probability=row.points_chance,
                    position_probabilities=tuple(probabilities[index]),
                )
                for index, (driver, row) in enumerate(summary.iterrows())
            )
            runs.append(SimulationRun(
                arm=arm, seed=seed, n_sims=n_sims,
                grid_loss_multiplier=multiplier, drivers=drivers,
            ))
    return ExperimentResult(snapshot_id=snapshot.snapshot_id, runs=tuple(runs))


if __name__ == '__main__':
    proposal = ExperimentProposal.model_validate_json(sys.stdin.buffer.read())
    result = run_scenario(Path(sys.argv[1]), proposal)
    sys.stdout.buffer.write(result.model_dump_json().encode('utf-8'))
