"""Calendar timing adjustment for the dynamic chip planner (scripts.cc57_calendar).

The joint scheduler treats every future chip gain as a known quantity, but each
future gain is a point forecast from today's quote. Picking the best of many
noisy windows overstates what waiting is worth (winner's curse), so the planner
holds chips too long. Each variant corrects this by shrinking future gains
toward that chip's typical future window. More competing windows means more
shrinkage. Weeks where several chips compete for the same window are also
discounted, because only one chip can take each week. The current week is
untouched, which makes using a chip now relatively more attractive when future
peaks are not clearly better.

Only the supplied future gain dicts are read. events, rnd and state are
accepted for interface compatibility. Final Fix gains are copied unchanged.
Inputs are never mutated. Non-positive and absent gains stay as they are.
"""

FIX = 'final_fix'

PARAMS = {
    'calendar_shrink': dict(shrink=0.30, adaptive=0.00, contest=0.00),
    'calendar_option': dict(shrink=0.00, adaptive=0.55, contest=0.00),
    'calendar_contest': dict(shrink=0.20, adaptive=0.00, contest=0.25),
}


def _params(policy):
    """Resolve a variant name or an explicit parameter mapping."""
    return dict(PARAMS[policy]) if isinstance(policy, str) else dict(policy)


def _weight(p, n):
    """Shrinkage weight, growing with the number of competing windows n."""
    if n < 2:
        return 0.
    return min(max(p['shrink'] + p['adaptive'] * (1. - n ** -0.5), 0.), 0.9)


def _stats(gains, chips):
    """Mean, max and count of positive future gains per chip."""
    out = {}
    for c in chips:
        vals = [float(g[c]) for g in gains if g.get(c, 0) > 0]
        out[c] = (sum(vals) / len(vals), max(vals), len(vals)) if vals else None
    return out


def _pressure(week, chip, chips, stats):
    """Average strength of rival chips in this week relative to their best window."""
    rivals = [c for c in chips if c != chip]
    if not rivals:
        return 0.
    total = sum(week[c] / stats[c][1] for c in rivals if week.get(c, 0) > 0 and stats[c])
    return min(total / len(rivals), 1.)


def _value(p, week, chip, chips, stats):
    """Adjusted gain for one chip in one week; positive inputs stay positive."""
    mean, _, n = stats[chip]
    v = float(week[chip])
    shrunk = v - _weight(p, n) * (v - mean)
    return shrunk * (1. - p['contest'] * _pressure(week, chip, chips, stats))


def adjust(policy, gains, events, rnd, state):
    """Return new future gain dicts (rounds rnd+1 onward) with timing corrections."""
    p = _params(policy)
    chips = sorted({c for week in gains for c in week if c != FIX})
    stats = _stats(gains, chips)
    result = []
    for week in gains:
        new = dict(week)
        for c in chips:
            if week.get(c, 0) > 0 and stats[c]:
                new[c] = round(_value(p, week, c, chips, stats), 6)
        result.append(new)
    return result