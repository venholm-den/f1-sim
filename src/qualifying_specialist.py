"""Offline qualifying model. Fit exclusively on earlier driver-level snapshots."""
import numpy as np
import pandas as pd
from scipy.special import expit
from scipy.optimize import brentq

from src.race_ensemble import _align, _check, slot_podium


def features(sim, q, recent):
    """Standardise earlier positions to the current field. Missing history falls back to Q."""
    n = len(q)
    historical = []
    for field in recent[-5:]:
        scale = (n-1)/(len(field)-1)
        prior = field[['grid_position', 'actual_position']].reindex(q.index)
        historical.append((prior-1)*scale+1)
    if historical:
        form = pd.concat(historical).groupby(level=0).mean().reindex(q.index)
        grid = form.grid_position.fillna(q)
        finish = form.actual_position.fillna(q)
    else:
        grid = finish = q
    return np.column_stack([np.ones(n), (q-1)/5, np.log(q),
                            (sim.avg_finish-q)/5, sim.podium_chance,
                            (grid-q)/5, (finish-q)/5])


def conservative_order(finish, qualifying):
    """Shrink toward qualifying for ranking only. Keep numeric estimates separate."""
    q = _align(qualifying, finish.index)
    slot_podium(q)
    if not finish.between(1, len(q)).all():
        raise ValueError('Invalid numeric finish')
    return ((finish + q)/2).rank()


def fit(design, actual, grid):
    """Smooth absolute-error regression for finish; regularised logistic fit for podium."""
    median = np.zeros(design.shape[1])
    podium = median.copy()
    penalty = np.eye(len(median))
    penalty[0, 0] = 0
    residual = actual - grid
    for _ in range(20):
        w = 1 / np.hypot(.25, residual - design @ median)
        median = np.linalg.solve((design.T*w) @ design + 12*penalty, design.T @ (w*residual))
        p = expit(design @ podium)
        gradient = design.T @ (p - (actual <= 3)) + 4*penalty @ podium
        hessian = (design.T*(p*(1-p))) @ design + 4*penalty
        podium -= np.linalg.solve(hessian, gradient)
    return median, podium


class History:
    def __init__(self):
        self.keys = []
        self.recent = []
        self.samples = []

    def _inputs(self, origin, simulation, qualifying):
        if self.keys and self.keys[-1] >= origin:
            raise ValueError('History must be strictly earlier than the forecast')
        idx = simulation.index.rename('Driver')
        sim = _check(simulation, idx)
        q = _align(qualifying, idx)
        slot_podium(q)  # Validate the complete order.
        return sim, q, features(sim, q, self.recent)

    def observe(self, origin, frame):
        sim, q, x = self._inputs(origin, frame, frame.grid_position)
        actual = frame.actual_position.reindex(sim.index)
        if sorted(actual) != list(range(1, len(sim)+1)):
            raise ValueError('Complete numeric result required')
        self.keys.append(origin)
        self.samples.append((x, actual.to_numpy(copy=True), q.to_numpy(copy=True)))
        self.recent = [*self.recent[-4:], frame[['grid_position','actual_position']].copy()]

    def predict(self, origin, simulation, qualifying):
        sim, q, x = self._inputs(origin, simulation, qualifying)
        if len(self.keys) < 20:
            raise ValueError('Need at least twenty prior races')
        median, podium = fit(*(np.concatenate(parts) for parts in zip(*self.samples)))
        logits = x @ podium
        intercept = brentq(lambda b: expit(logits+b).sum()-3, -max(logits)-40, 40-min(logits))
        return sim.assign(avg_finish=(q+x @ median).clip(1, len(q)),
                          podium_chance=expit(logits+intercept))


def predict(origin, simulation, qualifying, history):
    state = History()
    for key, event in sorted(history.items()):
        state.observe(key, event)
    return state.predict(origin, simulation, qualifying)
