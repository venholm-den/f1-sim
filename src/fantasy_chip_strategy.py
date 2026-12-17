"""Offline chip comparisons for the local five-driver, two-constructor rules."""
from math import isfinite

import numpy as np

from src.fantasy_season_policy import CHIPS, State, _market, final_fix, reserve
from src.fantasy_team import _combos


def _lineup(ds, cs, state, free, chip, draws, clipped):
    # Existing season policy uses 2 + carry. A manually entered team may
    # have already used part or all of that allowance before comparison.
    owned = set(state.assets)
    budget = sum(a['price'] for a in ds + cs if a['code'] in owned) + state.bank if owned else 100.
    d = _combos(ds, 5, set(), set(), 'drivers')
    c = _combos(cs, 2, set(), set(), 'constructors')

    def group(items, indices):
        costs = np.array([a['price'] for a in items])[indices].sum(1)
        changes = np.array([a['code'] not in owned for a in items])[indices].sum(1)
        means = np.array([clipped[a['code']] if chip == 'no_negative' else a['points']
                          for a in items], dtype=float)[indices]
        return costs, changes, means

    dc, dm, dp = group(ds, d)
    cc, cm, cp = group(cs, c)
    order = np.argsort(-dp, axis=1, kind='stable')
    top, second = order[:, 0], order[:, 1]
    rows = np.arange(len(d))
    bonus = dp[rows, top]
    if chip == 'triple_boost':
        bonus = 2 * bonus + dp[rows, second]
    if chip == 'autopilot':
        # Estimate the uplift over a fixed boost, keeping full-run driver means.
        # Shared simulation IDs preserve correlations across the sampled drivers.
        draws = draws[:, _sample(draws.shape[1])]
        batch = max(1, 150000 // draws.shape[1])
        for start in range(0, len(d), batch):
            part = d[start:start + batch]
            section = slice(start, start + len(part))
            fixed = draws[part[np.arange(len(part)), top[section]]]
            bonus[section] += (draws[part].max(axis=1) - fixed).mean(axis=1)
    best = None
    driver_total = dp.sum(1) + bonus
    for j, team_total in enumerate(cp.sum(1)):
        cost = dc + cc[j]
        changes = dm + cm[j] if owned else np.zeros(len(d), dtype=int)
        allowance = 7 if chip in ('wildcard', 'limitless') else free
        penalty = -10 * np.maximum(changes - allowance, 0)
        net = driver_total + team_total + penalty
        if chip != 'limitless':
            net[cost > budget + 1e-8] = -np.inf
        ties = np.flatnonzero(net == net.max())
        if not np.isfinite(net[ties[0]]):
            continue
        i = ties[np.lexsort((cost[ties], changes[ties]))[0]]
        rank = (float(net[i]), -int(changes[i]), -float(cost[i]))
        if best is None or rank > best[0]:
            best = rank, i, j, int(penalty[i])
    if best is None:
        raise ValueError('No affordable roster.')
    (net, moves, negative_cost), i, j, fee = best
    drivers = [ds[k]['code'] for k in d[i]]
    constructors = [cs[k]['code'] for k in c[j]]
    assets = set(drivers + constructors)
    restore = chip == 'limitless'
    carry = bool(owned and chip not in ('wildcard', 'limitless') and -moves < free)
    return dict(chip=chip, drivers=drivers, constructors=constructors,
                boost=drivers[second[i] if chip == 'triple_boost' else top[i]],
                triple=drivers[top[i]] if chip == 'triple_boost' else None,
                cost=round(-negative_cost, 6), budget=round(budget, 6), expected_net=round(net, 6),
                transfers=-moves, transfers_in=sorted(assets - owned) if owned else [],
                transfers_out=sorted(owned - assets), penalty=fee, restores=restore,
                next_free=2 + int(carry), next_bank=state.bank if restore else round(budget + negative_cost, 6))


def _sample(n):
    if n <= 1024:
        return slice(None)
    return np.random.default_rng(42).choice(n, size=1024, replace=False)


def _aligned(ds, draws):
    try:
        matrix = np.array([draws[a['code']] for a in ds], dtype=float)
        if (matrix.ndim == 2 and matrix.shape[1] and np.isfinite(matrix).all()
                and np.allclose(matrix.mean(axis=1), [a['points'] for a in ds], atol=.05, rtol=0)):
            return matrix
    except (ValueError, TypeError, KeyError):
        pass
    return None


def chip_strategy(week, current, bank, free_transfers, *, rounds_left, used=(), draws=None,
                  clipped=None, played=1):
    """Return a no-chip optimum and the incremental value of each eligible chip."""
    if (type(rounds_left) is not int or rounds_left < 1 or type(played) is not int
            or type(free_transfers) is not int or free_transfers not in range(4)
            or (not current and bank != 0)):
        raise ValueError('Invalid season or transfer inputs.')
    state = State(tuple(current), bank, int(free_transfers == 3), frozenset(used), played)
    ds, cs = _market(week['drivers'], week['constructors'])
    if current and (len(current) != 7 or any(sum(a['code'] in current for a in group) != count
                                           for group, count in ((ds, 5), (cs, 2)))):
        raise ValueError('Held team requires five current drivers and two constructors.')
    matrix = _aligned(ds, draws)
    try:
        valid_clip = all(isfinite(clipped[a['code']]) and clipped[a['code']] >= max(0, a['points']) - 1e-8
                         for a in ds + cs)
    except (TypeError, KeyError):
        valid_clip = False
    baseline = _lineup(ds, cs, state, free_transfers, None, None, None)
    selected, advantage = baseline, 0
    alternatives = []
    for chip in CHIPS:
        reason = None
        if chip in state.used:
            reason = 'already_used'
        elif chip == 'final_fix':
            reason = 'post_qualifying_only'
        elif not played and chip in ('wildcard', 'limitless'):
            reason = 'unlocks_after_first_round'
        elif chip == 'autopilot' and matrix is None:
            reason = 'needs_aligned_simulated_scores'
        elif chip == 'no_negative' and not valid_clip:
            reason = 'needs_per_category_scoring'
        hurdle = round(reserve(chip, rounds_left), 6)
        lineup = gain = None
        if reason is None:
            lineup = _lineup(ds, cs, state, free_transfers, chip, matrix, clipped)
            gain = round(lineup['expected_net'] - baseline['expected_net'], 6)
            if gain - hurdle > advantage + 1e-8:
                selected, advantage = lineup, gain - hurdle
        alternatives.append(dict(chip=chip, available=reason is None, reason=reason,
                                 gain=gain, reserve=hurdle, lineup=lineup))
    return dict(recommended=selected['chip'], baseline=baseline, selected=selected,
                alternatives=alternatives, current=list(current), bank=bank, used=sorted(state.used),
                autopilot_draws=min(matrix.shape[1], 1024) if matrix is not None else 0,
                rounds_left=rounds_left, free_transfers=free_transfers, played=played,
                driver_codes=[a['code'] for a in ds])


def final_fix_strategy(report, prices, remaining_points, *, qualifying_end, forecast_at, as_of,
                       race_start, locked_chip=None):
    """Assess the locked baseline after qualifying, before the GP. All clocks must be aware."""
    times = (qualifying_end, forecast_at, as_of, race_start)
    if (any(t is None or t.utcoffset() is None for t in times)
            or not qualifying_end <= forecast_at <= as_of < race_start):
        raise ValueError('Final Fix needs a post-qualifying forecast before race start.')
    if locked_chip or not report['played'] or 'final_fix' in report['used']:
        return None
    state = State(tuple(report['current']), report['bank'], int(report['free_transfers'] == 3),
                  frozenset(report['used']), report['played'])
    codes = set(report['driver_codes'])
    if (set(remaining_points) != codes or not codes <= prices.keys()
            or any(not isfinite(prices[c]) or prices[c] <= 0 or not isfinite(remaining_points[c])
                   for c in codes)):
        raise ValueError('Final Fix needs driver-only remaining forecasts and valid prices.')
    fix = final_fix(state, report['baseline'], prices, remaining_points, rounds_left=report['rounds_left'])
    if fix is None:
        return None
    return {**fix, 'price_delta': prices[fix['incoming']] - prices[fix['outgoing']]}


def _points(lineup, scores):
    assets = lineup['drivers'] + lineup['constructors']
    if any(code not in scores or not isfinite(scores[code]) for code in assets):
        raise ValueError('Incomplete asset scores.')
    bonus = (max(scores[c] for c in lineup['drivers']) if lineup['chip'] == 'autopilot'
             else scores[lineup['boost']])
    if lineup['triple']:
        bonus += 2 * scores[lineup['triple']]
    return sum(scores[c] for c in assets) + bonus


def settle(report, chip, actual, *, no_negative=None, fix=None, remaining_actual=None):
    """Score a chosen pre-lock alternative. Supply full weekend scores and, for a Fix,
    the subset earned after the swap. Return inputs for the next week, without mutation.
    """
    if report['rounds_left'] < 1:
        raise ValueError('Season completed.')
    lineup = report['baseline']
    if chip is not None:
        lineup = next((a['lineup'] for a in report['alternatives']
                       if a['chip'] == chip and a['available']), None)
        if not lineup or chip in report['used']:
            raise ValueError('Chip unavailable.')
    if chip == 'no_negative':
        if no_negative is None or any(no_negative.get(c, -1) < max(0, actual[c])
                                     for c in lineup['drivers'] + lineup['constructors']):
            raise ValueError('Supply category-floored No Negative scores.')
        actual = no_negative
    total = _points(lineup, actual) + lineup['penalty']
    if fix is not None:
        old, new = fix['outgoing'], fix['incoming']
        if (chip is not None or not report['played'] or 'final_fix' in report['used']
                or fix['chip'] != 'final_fix' or old not in lineup['drivers']
                or new not in report['driver_codes'] or new in lineup['drivers']
                or not isfinite(fix['price_delta']) or fix['price_delta'] > lineup['next_bank'] + 1e-8
                or remaining_actual is None or any(c not in remaining_actual or not isfinite(remaining_actual[c])
                                                  for c in (old, new))):
            raise ValueError('Invalid Final Fix settlement.')
        chip = 'final_fix'
        total += (remaining_actual[new] - remaining_actual[old]) * (2 if old == lineup['boost'] else 1)
    next_team = report['current'] if lineup['restores'] else lineup['drivers'] + lineup['constructors']
    used = sorted(set(report['used']) | ({chip} if chip else set()))
    return dict(net=round(total, 6), chip=chip,
                next_week=dict(current=list(next_team), bank=lineup['next_bank'],
                               free_transfers=lineup['next_free'], played=report['played'] + 1,
                               used=used, rounds_left=report['rounds_left'] - 1))
