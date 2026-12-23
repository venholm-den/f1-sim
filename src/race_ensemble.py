"""Experimental, read-only race estimates. Inputs must share a forecast cutoff."""
import numpy as np
import pandas as pd

COLUMNS = ['avg_finish', 'podium_chance', 'dnf_chance']
# 77 development races, 2021-24. Remaining nine podiums are pooled across the tail.
PODIUM_COUNTS = (60, 50, 40, 32, 18, 8, 6, 2, 3, 3)


def _align(values, index):
    if (values.index.has_duplicates or set(values.index) != set(index)
            or not np.isfinite(values.to_numpy(dtype=float)).all()):
        raise ValueError('Unmatched drivers or non-finite forecasts')
    return values.reindex(index).astype(float)


def _check(frame, index):
    frame = _align(frame[COLUMNS], index)
    if (not frame.avg_finish.between(1, len(index)).all()
            or not frame.podium_chance.between(0, 1).all()
            or not np.isclose(frame.podium_chance.sum(), 3)
            or not frame.dnf_chance.between(0, 1).all()):
        raise ValueError('Invalid forecast range or podium total')
    return frame


def slot_podium(qualifying):
    n = len(qualifying)
    if n < 11 or sorted(qualifying) != list(range(1, n+1)):
        raise ValueError('Complete qualifying order required')
    rates = np.array([*PODIUM_COUNTS, *([9/(n-10)]*(n-10))])/77
    return pd.Series(rates[qualifying.astype(int)-1], index=qualifying.index)


def predict(stage, simulation, *, form=None, estimated_grid=None, podium_grid=None,
            qualifying=None, retirement=None):
    """Return avg_finish, podium_chance and dnf_chance indexed by Driver.

    Early forecasts use earlier race form and projected grid positions. At FP2,
    supply a second grid without extra practice weighting for podium estimation.
    The retirement series is a separately forecast all-cause risk.
    """
    idx = simulation.index.rename('Driver')
    if idx.hasnans or len(idx) < 3:
        raise ValueError('Invalid roster')
    sim = _check(simulation, idx)
    if form is not None:
        form = _check(form, idx)
    if stage == 'Q':
        if qualifying is None or estimated_grid is not None or podium_grid is not None:
            raise ValueError('Q requires observed qualifying')
        q = _align(qualifying, idx)
        finish = (sim.avg_finish + q)/2
        podium = .55*sim.podium_chance + .45*slot_podium(q)
    elif stage in ('PRE', 'FP2'):
        if (form is None or estimated_grid is None or qualifying is not None
                or (stage == 'PRE' and podium_grid is not None)):
            raise ValueError('Incorrect early-stage inputs')
        grid = _align(estimated_grid, idx)
        ranks = grid if podium_grid is None else _align(podium_grid, idx)
        if not grid.between(1, len(idx)).all() or not ranks.between(1, len(idx)).all():
            raise ValueError('Invalid estimated grid')
        finish = (sim.avg_finish + form.avg_finish + 2*grid)/4
        curve = np.exp(-(ranks.rank()-1)/4)
        podium = (sim.podium_chance + form.podium_chance + 6*curve/curve.sum())/4
    else:
        raise ValueError('Unsupported stage')
    if retirement is None:
        prior = form.dnf_chance if form is not None else .12768798109355384
        risk = .25*sim.dnf_chance + .75*prior
    else:
        risk = _align(retirement, idx)
    return _check(pd.DataFrame(dict(avg_finish=finish, podium_chance=podium, dnf_chance=risk)), idx)
