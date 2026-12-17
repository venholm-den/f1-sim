"""Offline season decision policy. No account, credentials, scheduler, or network."""
from __future__ import annotations

from dataclasses import dataclass, replace
from math import isfinite
from typing import Mapping

import numpy as np

from src.fantasy_team import _combos

CHIPS = ('autopilot', 'triple_boost', 'no_negative', 'wildcard', 'limitless', 'final_fix')
# Policy assumptions, not Fantasy rules or calibrated promotion settings.
RESERVE = {'autopilot': 4, 'triple_boost': 28, 'no_negative': 12,
           'wildcard': 12, 'limitless': 25, 'final_fix': 12}


@dataclass(frozen=True)
class State:
    assets: tuple[str, ...] = ()
    bank: float = 0.0
    carry: int = 0
    used: frozenset[str] = frozenset()
    played: int = 0

    def __post_init__(self):
        if (self.carry not in (0, 1) or self.played < 0 or not isfinite(self.bank) or self.bank < 0
                or len(self.assets) != len(set(self.assets)) or self.used - set(CHIPS)
                or bool(self.assets) != bool(self.played)):
            raise ValueError('Invalid Fantasy state.')


def reserve(chip, rounds_left):
    """Save chips for a stronger opportunity; let the hurdle fall near season end."""
    return RESERVE[chip] * min(1, max(0, rounds_left - 1) / 6)


def _market(drivers, constructors):
    ds, cs = (sorted(items, key=lambda row: row['code']) for items in (drivers, constructors))
    rows = ds + cs
    if len({a['code'] for a in rows}) != len(rows) or any(
        not isfinite(float(a['price'])) or float(a['price']) <= 0 or not isfinite(float(a['points'])) for a in rows
    ):
        raise ValueError('Market needs unique assets with verified prices and finite forecasts.')
    return ds, cs


def _optimise(ds, cs, state, chip, draws=None, clipped=None):
    dset = _combos(ds, 5, set(), set(), 'drivers')
    cset = _combos(cs, 2, set(), set(), 'constructors')
    owned = set(state.assets)
    unlimited = chip == 'limitless'
    free = 7 if not owned or chip in {'wildcard', 'limitless'} else 2 + state.carry
    # In-game funding may eventually be supplied by a verified account adapter.
    budget = sum(a['price'] for a in ds + cs if a['code'] in owned) + state.bank if owned else 100.0
    prices = [np.array([a['price'] for a in group]) for group in (ds, cs)]
    dc, cc = prices[0][dset].sum(1), prices[1][cset].sum(1)
    if chip == 'no_negative':
        dmean, cmean = [np.array([clipped[a['code']] for a in group]) for group in (ds, cs)]
    else:
        dmean, cmean = [np.array([a['points'] for a in group]) for group in (ds, cs)]
    dp = dmean[dset]
    cp = cmean[cset].sum(1)
    sort = np.argsort(-dp, axis=1, kind='stable')
    row_index = np.arange(len(dset))
    top = sort[:, 0]
    second = sort[:, 1]
    bonus = dp[row_index, top]
    if chip == 'autopilot':
        matrix = np.vstack([draws[a['code']] for a in ds])
        bonus = np.empty(len(dset))
        # Keep peak memory bounded across Monte Carlo samples.
        block = max(1, 750_000 // (5 * matrix.shape[1]))
        for lo in range(0, len(dset), block):
            hi = min(lo + block, len(dset))
            bonus[lo:hi] = matrix[dset[lo:hi]].max(axis=1).mean(axis=1)
    if chip == 'triple_boost':
        bonus = dp[row_index, top] * 2 + dp[row_index, second]
    scores = dp.sum(1) + bonus
    new_d = np.array([a['code'] not in owned for a in ds], dtype=int)[dset].sum(1)
    new_c = np.array([a['code'] not in owned for a in cs], dtype=int)[cset].sum(1)
    best = None
    for pair, (cost, points) in enumerate(zip(cc, cp)):
        allowed = np.flatnonzero((dc + cost <= budget + 1e-8) | unlimited)
        if not len(allowed):
            continue
        transfers = (new_d[allowed] + new_c[pair]) if owned else np.zeros(len(allowed), int)
        penalty = -10 * np.maximum(transfers - free, 0)
        net = scores[allowed] + points + penalty
        order = np.lexsort((dc[allowed], transfers, -net))
        j, = order[:1]
        i = allowed[j]
        rank = (float(net[j]), -int(transfers[j]), -float(dc[i] + cost))
        if best is None or rank > best[0]:
            regular_slot = second[i] if chip == 'triple_boost' else top[i]
            best = rank, {'chip': chip,
                'drivers': [ds[k]['code'] for k in dset[i]],
                'constructors': [cs[k]['code'] for k in cset[pair]],
                'boost': ds[dset[i, regular_slot]]['code'],
                'triple': ds[dset[i, top[i]]]['code'] if chip == 'triple_boost' else None,
                'cost': round(float(dc[i] + cost), 6), 'budget': round(budget, 6),
                'transfers': int(transfers[j]), 'penalty': int(penalty[j]), 'expected_net': float(net[j])}
    if best is None:
        raise ValueError('No legal lineup fits the observed budget.')
    return best[1]


def decide(drivers, constructors, state, *, rounds_left, draws=None, clipped=None, allow_chips=True):
    """Choose one pre-lock chip or save it. Missing chip data never gets guessed.

    draws: aligned driver score draws from the same simulations.
    clipped: expected asset score after flooring each official scoring category.
    """
    if not isinstance(rounds_left, int) or isinstance(rounds_left, bool) or rounds_left < 1:
        raise ValueError('Rounds remaining must include the current round.')
    ds, cs = _market(drivers, constructors)
    if state.assets and (len(set(state.assets) & {a['code'] for a in ds}) != 5
                         or len(set(state.assets) & {a['code'] for a in cs}) != 2
                         or len(state.assets) != 7):
        raise ValueError('Held roster is missing from the verified market.')
    base = _optimise(ds, cs, state, None)
    if not allow_chips:
        return {**base, 'gain': 0.0, 'reserve': 0, 'alternatives': [], 'unavailable': {}}
    draws_ok = bool(draws) and {a['code'] for a in ds} <= set(draws)
    if draws_ok:
        arrays = [np.asarray(draws[a['code']], dtype=float) for a in ds]
        draws_ok = (len({arr.shape for arr in arrays}) == 1 and arrays[0].ndim == 1
                    and arrays[0].size > 0 and all(np.isfinite(arr).all() for arr in arrays)
                    and all(np.isclose(arr.mean(), a['points'], atol=.05, rtol=0)
                            for arr, a in zip(arrays, ds)))
    clipped_ok = bool(clipped) and {a['code'] for a in ds + cs} <= set(clipped) and all(
        isfinite(clipped[a['code']]) and clipped[a['code']] >= max(0, a['points']) - 1e-8 for a in ds + cs
    )
    choices = []
    unavailable = {}
    for chip in CHIPS:
        if chip in state.used:
            unavailable[chip] = 'already_used'
        elif chip == 'final_fix':
            unavailable[chip] = 'post_qualifying_only'
        elif chip in {'wildcard', 'limitless'} and state.played == 0:
            unavailable[chip] = 'unlocks_after_first_round'
        elif chip == 'autopilot' and not draws_ok:
            unavailable[chip] = 'needs_aligned_simulated_scores'
        elif chip == 'no_negative' and not clipped_ok:
            unavailable[chip] = 'needs_per_category_scoring'
        else:
            choice = _optimise(ds, cs, state, chip, draws, clipped)
            hurdle = reserve(chip, rounds_left)
            gain = choice['expected_net'] - base['expected_net']
            choices.append({**choice, 'gain': gain, 'reserve': hurdle})
    useful = [choice for choice in choices if choice['gain'] - choice['reserve'] > 1e-8]
    best = max(useful, key=lambda a: a['gain'] - a['reserve']) if useful else {**base, 'gain': 0.0, 'reserve': 0}
    return {**best, 'alternatives': [{'chip': a['chip'], 'gain': a['gain'], 'reserve': a['reserve']}
                                     for a in choices], 'unavailable': unavailable}


def advance(state, decision):
    """Advance local replay state only after the decision locks."""
    chip = decision['chip']
    if chip in state.used:
        raise ValueError('Chip was already used.')
    used = state.used | ({chip} if chip else set())
    if chip == 'limitless':
        return replace(state, carry=0, used=used, played=state.played + 1)
    restore = tuple(decision['drivers'] + decision['constructors'])
    # No carry is awarded on a first draft or a Wildcard in this policy, pending
    # platform verification of the latter. Limitless is handled above.
    carry = int(state.played > 0 and chip != 'wildcard' and decision['transfers'] < 2)
    bank = max(0.0, round(decision['budget'] - decision['cost'], 6))
    return State(restore, bank, carry, used, state.played + 1)


def final_fix(state, locked, prices, remaining_points, *, rounds_left):
    """Decide an eligible post-Q swap from forecasts for the remaining sessions only.

    Only the existing bank can fund the difference at the observed prices.
    No mutation: call advance on the original locked lineup and record the chip
    used separately after this proposed one-week swap is verified.
    """
    if not state.played or 'final_fix' in state.used or locked['chip']:
        return None
    selected = set(locked['drivers'])
    held_cash = locked['budget'] - locked['cost']
    if any(code not in prices or code not in remaining_points for code in selected):
        return None
    candidates = []
    for outgoing in sorted(selected):
        for incoming in sorted(remaining_points.keys() - selected):
            if incoming not in prices or prices[incoming] > prices[outgoing] + held_cash + 1e-8:
                continue
            gain = (remaining_points[incoming] - remaining_points[outgoing]) * (
                2 if locked['boost'] == outgoing else 1)
            candidates.append((gain, outgoing, incoming))
    hurdle = reserve('final_fix', rounds_left)
    if not candidates or (best := max(candidates))[0] <= hurdle + 1e-8:
        return None
    gain, outgoing, incoming = best
    return {'chip': 'final_fix', 'outgoing': outgoing, 'incoming': incoming,
            'boost': incoming if locked['boost'] == outgoing else locked['boost'],
            'expected_gain_remaining': gain, 'reserve': hurdle}


def resolve_final_fix(state, locked, proposal):
    """Settle the frozen lineup after the weekend, restoring a Final Fix swap."""
    advanced = advance(state, locked)
    if proposal is None:
        return advanced
    if (locked['chip'] or not state.played or 'final_fix' in state.used
            or proposal['outgoing'] not in locked['drivers']
            or proposal['incoming'] in locked['drivers'] + locked['constructors']):
        raise ValueError('Invalid Final Fix acceptance.')
    return replace(advanced, used=advanced.used | {'final_fix'})
