"""Versioned contracts for the qualifying grid-sensitivity scenario."""

from datetime import timezone
from hashlib import sha256
import json
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

Hash = Annotated[str, Field(pattern=r'^[0-9a-f]{64}$')]
Seed = Annotated[int, Field(ge=0, le=2**32 - 1)]
Probability = Annotated[float, Field(ge=0, le=1)]
Arm = Literal['baseline', 'variant']


class ResearchModel(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid', frozen=True, allow_inf_nan=False)


class FileHash(ResearchModel):
    name: str
    sha256: Hash


class RaceSnapshot(ResearchModel):
    schema_version: Literal[1] = 1
    snapshot_id: Hash
    year: int = Field(ge=1950)
    round: int = Field(gt=0)
    event: str = Field(min_length=1)
    stage: Literal['Q'] = 'Q'
    cutoff_utc: AwareDatetime
    captured_at_utc: AwareDatetime
    race_start_utc: AwareDatetime
    roster: tuple[str, ...] = Field(min_length=2)
    artifacts: tuple[FileHash, ...]
    original_seed: Seed
    original_simulations: int = Field(ge=1, le=100_000)

    @model_validator(mode='after')
    def check_snapshot(self):
        times = (self.cutoff_utc, self.captured_at_utc, self.race_start_utc)
        if any(value.utcoffset() != timezone.utc.utcoffset(value) for value in times):
            raise ValueError('Snapshot timestamps must use UTC.')
        if not self.cutoff_utc <= self.captured_at_utc < self.race_start_utc:
            raise ValueError('Snapshot cutoff and capture must precede the race.')
        if any(not driver.strip() for driver in self.roster) or len(set(self.roster)) != len(self.roster):
            raise ValueError('Snapshot needs a unique, complete driver roster.')
        return self


class Budget(ResearchModel):
    simulations_per_arm_seed: int = Field(default=5_000, ge=100, le=50_000)
    max_runtime_seconds: int = Field(default=180, ge=1, le=1_800)


class GridLossVariant(ResearchModel):
    kind: Literal['grid_loss'] = 'grid_loss'
    reduction_fraction: float = Field(default=0.15, gt=0, le=1)


class ExperimentProposal(ResearchModel):
    schema_version: Literal[1] = 1
    snapshot_id: Hash
    classification: Literal['scenario'] = 'scenario'
    primary_metric: Literal['expected_finish_delta'] = 'expected_finish_delta'
    variant: GridLossVariant = GridLossVariant()
    seeds: tuple[Seed, ...] = Field(default=(42, 123, 777), min_length=1, max_length=10)
    budget: Budget = Budget()

    @field_validator('seeds')
    @classmethod
    def canonicalize_seeds(cls, seeds):
        return tuple(sorted(seeds))

    @model_validator(mode='after')
    def check_budget(self):
        if len(set(self.seeds)) != len(self.seeds):
            raise ValueError('Seeds must be unique.')
        if 2 * len(self.seeds) * self.budget.simulations_per_arm_seed > 100_000:
            raise ValueError('Paired simulation budget exceeds 100,000 races.')
        return self


class DriverResult(ResearchModel):
    driver: str
    expected_finish: float = Field(ge=1)
    win_probability: Probability
    podium_probability: Probability
    top10_probability: Probability
    position_probabilities: tuple[Probability, ...]


class SimulationRun(ResearchModel):
    arm: Arm
    seed: Seed
    n_sims: int = Field(ge=100, le=50_000)
    grid_loss_multiplier: float = Field(ge=0, le=50)
    drivers: tuple[DriverResult, ...]


class ExperimentResult(ResearchModel):
    schema_version: Literal[1] = 1
    snapshot_id: Hash
    runs: tuple[SimulationRun, ...]


def content_id(model: ResearchModel) -> str:
    canonical = json.dumps(model.model_dump(mode='json'), sort_keys=True, separators=(',', ':'))
    return sha256(canonical.encode('utf-8')).hexdigest()
