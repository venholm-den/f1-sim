"""Offline rolling two-week Fantasy decisions. Future inputs must be forecasts."""
from math import isfinite

from src.fantasy_team import pick_teams
from src.model_config import FANTASY_SCORING


def plan_horizon(weeks, current, bank, free_transfers, *, rules=None, carry_cap=1, shortlist=4):
    """Search current contenders and optimise next week's response to each one.

    Each week uses pick_teams drivers/constructors, event and round. Supply
    the same asset universe throughout, with next-week *projected* prices.
    The first step is actionable. Replan at the next market instead of
    treating conditional purchases as guaranteed.
    """
    rules = {**FANTASY_SCORING['team'], **(rules or {})}
    allowance = rules['free_transfers']
    if len(weeks) not in (1, 2) or any(
            b['round'] != a['round'] + 1 for a, b in zip(weeks, weeks[1:])):
        raise ValueError('Supply one or two consecutive rounds.')
    if (not isfinite(bank) or bank < 0 or not current or len(set(current)) != len(current)
            or any(type(n) is not int or n < 0 for n in (free_transfers, carry_cap, shortlist))
            or not shortlist or free_transfers > allowance + carry_cap):
        raise ValueError('Invalid held team, cash, transfer allowance or shortlist.')
    universe = None
    for week in weeks:
        assets = week['drivers'] + week['constructors']
        identities = {a['code']: kind for kind in ('drivers', 'constructors') for a in week[kind]}
        if (len(assets) != len(identities) or (universe is not None and identities != universe)
                or any(not isfinite(a['price']) or a['price'] <= 0 or not isfinite(a['points'])
                       for a in assets)):
            raise ValueError('Expected consistent, unique, priced asset forecasts.')
        universe = identities

    def options(week, owned, cash, free, top=1, limit=None):
        teams = pick_teams(week['drivers'], week['constructors'], current=owned, bank=cash,
                           free_transfers=free, rules=rules, top=top, max_transfers=limit)
        for team in teams:
            moves = len(team['transfers_in'])
            yield dict(event=week['event'], round=week['round'],
                       assets=sorted(a['code'] for a in team['drivers'] + team['constructors']),
                       boost=team['boost'], bank=team['budget_left'], free_transfers=free,
                       next_free=allowance + min(carry_cap, max(0, free - moves)),
                       **{k: team[k] for k in ('expected_points', 'transfers_in', 'transfers_out',
                                               'transfer_penalty')})

    args = weeks[0], current, bank, free_transfers
    if len(weeks) == 1:
        step = next(options(*args))
        return dict(expected_points=step['expected_points'], steps=[step])
    candidates = list(options(*args, top=shortlist))
    # Preserve low-turnover alternatives even if all top contenders pay penalties.
    for limit in sorted({0, max(0, free_transfers - 1), free_transfers}):
        candidates.extend(options(*args, limit=limit))
    plans = {}
    for first in candidates:
        key = tuple(first['assets'])
        if key in plans:
            continue
        second = next(options(weeks[1], first['assets'], first['bank'], first['next_free']))
        score = round(first['expected_points'] + second['expected_points'], 2)
        plans[key] = dict(expected_points=score, steps=[first, second])
    return max(plans.values(), key=lambda p: p['expected_points'])
