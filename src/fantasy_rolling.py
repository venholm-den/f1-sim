"""Offline rolling Fantasy search over constrained candidate rosters."""
from math import isfinite

from src.fantasy_season_policy import reserve
from src.fantasy_team import pick_teams
from src.model_config import FANTASY_SCORING


def _shortlist(week, current, bank, free, rules):
    # Revalue the original holdings to generate affordable anchor teams. Every
    # transition separately checks affordability against its own holdings.
    for top, limit in ((5, None), (1, max(0, free - 1))):
        for pick in pick_teams(week['drivers'], week['constructors'], rules=rules,
                               current=current, bank=bank, free_transfers=free,
                               top=top, max_transfers=limit):
            yield tuple(sorted(a['code'] for a in pick['drivers'] + pick['constructors']))


def plan_rolling(weeks, current, bank, free_transfers, *, rules=None,
                 triple_available=True, rounds_left=None):
    """Beam search one to five projected rounds. Execute only step zero."""
    rules = {**FANTASY_SCORING['team'], **(rules or {})}
    if rounds_left is None:
        rounds_left = len(weeks)
    if (not 1 <= len(weeks) <= 5 or type(rounds_left) is not int or rounds_left < len(weeks)
            or any(a['round'] + 1 != b['round'] for a, b in zip(weeks, weeks[1:]))):
        raise ValueError('Supply one to five consecutive remaining rounds')
    allowance = rules['free_transfers']
    if (not current or len(set(current)) != len(current) or not isfinite(bank) or bank < 0
            or type(free_transfers) is not int or not 0 <= free_transfers <= allowance + 1
            or rules['boost_multiplier'] != 2 or rules['drivers'] < 2 or type(triple_available) is not bool):
        raise ValueError('Invalid holdings, allowance or boost settings')
    original = tuple(sorted(current))
    beam = {(original, bank, free_transfers, triple_available): (0., [])}
    identity = None
    candidates = {original}
    for index, week in enumerate(weeks):
        assets = week['drivers'] + week['constructors']
        kinds = {a['code']: k for k in ('drivers', 'constructors') for a in week[k]}
        if (len(kinds) != len(assets) or identity is not None and kinds != identity
                or any(not isfinite(a['price']) or a['price'] <= 0 or not isfinite(a['points']) for a in assets)):
            raise ValueError('Invalid or changing asset universe')
        identity = kinds
        candidates.update(_shortlist(week, current, bank, free_transfers, rules))
        prices = {a['code']: a['price'] for a in assets}
        points = {a['code']: a['points'] for a in assets}
        costs = {team: sum(prices[c] for c in team) for team in candidates}
        updated = {}
        for team in sorted(candidates):
            drivers = sorted((c for c in team if kinds[c] == 'drivers'), key=lambda c: -points[c])
            best, second = drivers[:2]
            base = sum(points[c] for c in team) + points[best]
            for (held, cash, free, available), (score, path) in beam.items():
                left = cash + costs[held] - costs[team]
                if left < -1e-8:
                    continue
                changes = len(set(team) - set(held))
                penalty = rules['transfer_penalty'] * max(0, changes - free)
                carry = allowance + int(changes < free)
                for use in ([False, True] if available else [False]):
                    value = base + penalty + (points[best] + points[second] if use else 0)
                    key = team, round(left, 2), carry, available and not use
                    if key in updated and updated[key][0] >= score + value:
                        continue
                    step = dict(event=week['event'], round=week['round'], assets=list(team),
                                bank=key[1], free_transfers=free, next_free=carry,
                                transfers_in=sorted(set(team)-set(held)), transfers_out=sorted(set(held)-set(team)),
                                boost=second if use else best, triple=best if use else None,
                                transfer_penalty=penalty, expected_points=round(value, 2))
                    updated[key] = score + value, path + [step]
        # Preserve both timing choices while pruning expensive branches.
        beam = {}
        for remaining in (True, False):
            cohort = [k for k in updated if k[-1] == remaining]
            for k in sorted(cohort, key=lambda k: -updated[k][0])[:5]:
                beam[k] = updated[k]

    def objective(k):
        future = rounds_left - len(weeks)
        return beam[k][0] + (reserve('triple_boost', future + 1) if k[-1] else 0)

    total, steps = beam[max(beam, key=objective)]
    return dict(expected_points=round(total, 2), steps=steps)
