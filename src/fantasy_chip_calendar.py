"""Plan the remaining one-use chips jointly. No market or outcome reads."""
from functools import lru_cache
from math import isfinite

from src.fantasy_season_policy import CHIPS, RESERVE


def schedule(opportunities, used=()):
    """Return the maximum total gain and one conditional chip per round, preferring to wait on ties."""
    if set(used) - set(CHIPS) or len(used) != len(set(used)):
        raise ValueError('Invalid spent chip inventory')
    for row in opportunities:
        if set(row) - set(CHIPS) or not all(isfinite(v) for v in row.values()):
            raise ValueError('Expected finite gains for known chips')

    @lru_cache(None)
    def solve(i, available):
        if i == len(opportunities):
            return 0., ()
        score, rest = solve(i + 1, available)
        path = (None,) + rest
        for chip in available:
            gain = opportunities[i].get(chip, 0)
            if gain <= 0:
                continue
            future, tail = solve(i + 1, tuple(c for c in available if c != chip))
            if gain + future > score + 1e-8:
                score, path = gain + future, (chip,) + tail
        return score, path

    value, path = solve(0, tuple(c for c in CHIPS if c not in used))
    return dict(total=round(value, 6), chips=list(path))


def opportunities(report):
    """Eligible pre-lock gains and a placeholder for the option of a post-Q swap."""
    gains = {a['chip']:a['gain'] for a in report['alternatives']
             if a['available'] and a['chip'] != 'final_fix'}
    if report['played'] and 'final_fix' not in report['used']:
        gains['final_fix'] = RESERVE['final_fix']
    return gains


def plan_calendar(report, future):
    """Final Fix in the path is a conditional review slot, never a pre-lock choice."""
    if len(future) + 1 != report['rounds_left']:
        raise ValueError('Supply the full remaining schedule')
    used = report['used']
    path = schedule([opportunities(report), *future], used)
    opening = path['chips'][0]
    action = None if opening == 'final_fix' else opening
    hurdle = None
    if action is None and report['played'] and 'final_fix' not in used:
        retained = schedule(future, used)['total']
        consumed = schedule(future, [*used, 'final_fix'])['total']
        hurdle = round(retained - consumed, 6)
    return dict(path, recommended=action, post_q_hurdle=hurdle)
