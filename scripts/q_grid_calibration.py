"""Offline qualifying calibration. Fit on 2021-24 and freeze before scoring 2025-26."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.race_scores import THRESHOLDS

ARCHIVE = Path('outputs/prediction_audit/20261121-tyre-penalties')
PROBS, LIMITS = zip(*THRESHOLDS)
METRICS = ['finish_mae', 'podium_brier', 'threshold_rps', 'dnf_brier']


def load(root):
    raw = (root/'verification.json').read_bytes()
    if sha256(raw).hexdigest() != 'a8a9f593f6e308af8a1464c60cb0575f1232b2f66552a7cac4877d08422d0d2c':
        raise ValueError('Unexpected verification manifest')
    verification = json.loads(raw)
    frames, hashes = [], {}
    for name in ('predictions.csv', 'components.csv'):
        file = root/name
        hashes[name] = sha256(file.read_bytes()).hexdigest()
        if hashes[name] != verification['artifact_sha256'][name]:
            raise ValueError(f'Archive checksum mismatch for {name}')
        frames.append(pd.read_csv(file))
    forecasts, features = frames
    forecasts = forecasts[forecasts.arm == 'no_direct_or_long_run']
    keys = ['year', 'round', 'event', 'session', 'split', 'dataset', 'Driver']
    data = forecasts.merge(features[keys + ['grid_position']], on=keys, validate='1:1')
    if len(data) != len(forecasts) or len(data) != len(features) or set(data.session) != {'Q'}:
        raise ValueError('Unmatched qualifying inputs')
    return data, hashes


def validate(race):
    n = len(race)
    for key in ('grid_position', 'actual_position'):
        if n <= 10 or sorted(race[key]) != list(range(1, n+1)):
            raise ValueError('Incomplete grid or result')
    if race.Driver.duplicated().any() or not race.actual_dnf.dropna().isin([0, 1]).all():
        raise ValueError('Invalid driver or outcome')
    p = race[list(PROBS)].to_numpy()
    if (not np.all((p >= 0) & (p <= 1)) or not np.allclose(p.sum(axis=0), LIMITS)
            or (np.diff(p, axis=1) < 0).any() or not race.dnf_chance.between(0, 1).all()
            or not race.avg_finish.between(1, n).all()):
        raise ValueError('Invalid archived forecast')


def grid_rates(history):
    # Keep the top ten slots separate. Pool the tail across variable field sizes.
    return np.mean([np.vstack([obs[:10], obs[10:].sum(axis=0)]) for obs in history], axis=0)


def predict(race, rates, shift, finish_weight, probability_weight):
    """Input is ordered by qualifying position. Each threshold preserves its field total."""
    n = len(race)
    if list(race.grid_position) != list(range(1, n+1)) or n < 19:
        raise ValueError('Expected a complete qualifying order of at least 19 cars')
    rates = np.asarray(rates)
    grid = np.vstack([rates[:10], np.tile(rates[10] / (n-10), (n-10, 1))])
    sim = race[list(PROBS)].to_numpy()
    p = sim + probability_weight * (grid - sim)
    finish = race.avg_finish.to_numpy() + finish_weight * (np.arange(1, n+1) - race.avg_finish.to_numpy())
    return finish, p, np.clip(race.dnf_chance.to_numpy() + shift, 0., 1.)


def scores(forecast, positions, observed, retired):
    finish, p, dnf = forecast
    losses = (p - observed) ** 2
    return dict(finish_mae=np.abs(finish - positions).mean(), podium_brier=losses[:, 1].mean(),
                threshold_rps=losses.mean(), dnf_brier=np.nanmean((dnf - retired) ** 2))


def fit(development):
    if not development.year.between(2021, 2024).all() or set(development.split) != {'development'}:
        raise ValueError('Development cutoff violated')
    weights = np.linspace(0, 1, 21)
    history, costs, shifts = [], [], []
    for _, race in development.groupby(['year', 'round'], sort=True):
        race = race.sort_values('grid_position')
        validate(race)
        positions = race.actual_position.to_numpy()
        observed = (positions[:, None] <= LIMITS).astype(float)
        if len(history) >= 20:
            rates = grid_rates(history)
            grid, p, _ = predict(race, rates, 0., 1., 1.)
            f = race.avg_finish.to_numpy()
            sim = race[list(PROBS)].to_numpy()
            mae = np.abs(f + weights[:, None] * (grid - f) - positions).mean(axis=1)
            rps = ((sim + weights[:, None, None] * (p - sim) - observed)**2).mean(axis=(1, 2))
            costs.append([mae, rps])
        history.append(observed)
        shifts.append((race.actual_dnf - race.dnf_chance).mean())
    if not np.isfinite(shifts).all():
        raise ValueError('Missing retirement outcomes for a full race')
    if not costs:
        raise ValueError('Insufficient development races')
    finish, prob = weights[np.argmin(np.mean(costs, axis=0), axis=1)]
    return dict(rates=grid_rates(history).tolist(), shift=float(np.mean(shifts)),
                finish_weight=float(finish), probability_weight=float(prob))


def prepare(root):
    data, hashes = load(root)
    model = fit(data[data.year <= 2024])
    later = data[data.year > 2024]
    if set(later.split) != {'later_diagnostic'} or set(later.year) != {2025, 2026}:
        raise ValueError('Unexpected diagnostic split')
    prior_risk = data[data.year <= 2024].groupby(['year', 'round']).actual_dnf.mean().mean()
    return model, prior_risk, hashes, later


def evaluate(data, model, prior_risk):
    rows = []
    for (year, rnd), race in data.groupby(['year', 'round']):
        race = race.sort_values('grid_position')
        validate(race)
        pos = race.actual_position.to_numpy()
        actual = (pos[:, None] <= LIMITS).astype(float)
        for arm, params in [('simulator', dict(model, shift=0., finish_weight=0., probability_weight=0.)),
                            ('grid', dict(model, shift=0., finish_weight=1., probability_weight=1.)),
                            ('calibrated', model)]:
            forecast = predict(race, **params)
            rows.append(dict(year=year, round=rnd, event=race.event.iloc[0], arm=arm,
                             flat_dnf_brier=((race.actual_dnf - prior_risk)**2).mean(),
                             known_dnf=race.actual_dnf.count(), drivers=len(race),
                             **scores(forecast, pos, actual, race.actual_dnf.to_numpy())))
    return pd.DataFrame(rows)


def captured_q():
    from scripts.race_stage_benchmark import prospective

    captures = pd.concat([f for f in prospective() if f.session.iat[0] == 'Q'])
    keys = ['year', 'round', 'Driver']
    grid = captures[captures.arm == 'qualifying_order'][keys + ['avg_finish']]
    q = captures[captures.arm == 'simulation'].merge(
        grid.rename(columns={'avg_finish': 'grid_position'}), on=keys, how='outer', validate='1:1')
    q['event'] = 'Captured Q'
    return q


def run(root, output):
    model, prior_risk, hashes, later = prepare(root)
    frame = evaluate(later, model, prior_risk)
    captures = captured_q()
    if set(zip(later.year, later['round'])) & set(zip(captures.year, captures['round'])):
        raise ValueError('Capture overlaps historical replay')
    extra = evaluate(captures, model, prior_risk)
    if len(extra) != 9 or not np.isfinite(extra[METRICS]).all().all():
        raise ValueError('Incomplete capture reanalysis')
    if len(frame) != 37*3 or not np.isfinite(frame[METRICS]).all().all():
        raise ValueError('Incomplete race scores')
    totals = frame.groupby('arm')[METRICS].mean()
    delta = (frame[frame.arm == 'calibrated'][METRICS].to_numpy()
             - frame[frame.arm == 'simulator'][METRICS].to_numpy())
    samples = np.random.default_rng(42).choice(delta, size=(10000, len(delta)), axis=0).mean(axis=1)
    lo, hi = np.quantile(samples, [.025, .975], axis=0)
    output.mkdir(parents=True, exist_ok=False)
    frame.to_csv(output/'events.csv', index=False)
    extra.to_csv(output/'capture_reanalysis.csv', index=False)
    print(extra.groupby('arm')[METRICS + ['flat_dnf_brier']].mean().to_string())
    totals.to_csv(output/'summary.csv')
    pd.DataFrame(dict(metric=METRICS, delta=delta.mean(axis=0), low=lo, high=hi)).to_csv(
        output/'paired.csv', index=False)
    (output/'model.json').write_text(json.dumps(dict(activated=False, inputs=hashes,
        training_years=[2021, 2022, 2023, 2024], prior_risk=prior_risk, model=model), indent=2, allow_nan=False))
    print(totals.to_string())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    run(ARCHIVE, parser.parse_args().output)
