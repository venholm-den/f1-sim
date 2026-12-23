"""Ordinary-weekend move chooser for the F1 Fantasy backtest (scripts.cc57_move).

Projections are re-centred within each asset group. Persistent constructor value comes
from a long pre-sprint average, and drivers use a short form window. Each candidate lineup
is the optimum under one projection-error scenario: the market projection, the
form-blended projection, or a shrunk (overconfident-error) projection. The candidate with
the lowest mean or maximum regret across these scenarios is chosen, and the prior lineup
wins ties. The chooser uses only the week's quotes, prior records and the scheduled
sprint flag. It is pure: no I/O and no mutation of its inputs.
"""
from src.fantasy_chip_strategy import State, _lineup, _market

PARAMS = {
    'move_persist': dict(short=3, long=24, weight=.5, shrink=.3, rule='mean'),
    'move_regret': dict(short=3, long=24, weight=.5, shrink=.3, rule='max'),
    'move_short': dict(short=2, long=12, weight=.35, shrink=.2, rule='max'),
}
EPS = 1e-6
SPRINT_SCALE = 1.25


def _form(prior, codes, window):
    """Mean non-sprint points over each code's last `window` scored appearances."""
    out = {}
    for code in codes:
        vals = [r[code]['actual_points'] - (r[code].get('sprint_points') or 0)
                for r in prior if code in r and r[code].get('actual_points') is not None]
        vals = vals[-window:] if window else []
        out[code] = sum(vals) / len(vals) if vals else None
    return out


def _scenario(group, form, weight, shrink, scale):
    """Re-centre group projections, shrink spread, then blend in relative form."""
    centre = sum(a['points'] for a in group) / len(group)
    known = [v for v in form.values() if v is not None]
    anchor = sum(known) / len(known) if known else 0.
    out = {}
    for a in group:
        rel = (1 - shrink) * (a['points'] - centre)
        f = form.get(a['code'])
        if weight and f is not None:
            rel = (1 - weight) * rel + weight * scale * (f - anchor)
        out[a['code']] = centre + rel
    return out


def _value(team, scores):
    assets = team['drivers'] + team['constructors']
    return sum(scores[c] for c in assets) + scores[team['boost']] + team['penalty']


def _candidate(ds, cs, context, free, scores, base):
    team = _lineup([dict(a, points=scores[a['code']]) for a in ds],
                   [dict(a, points=scores[a['code']]) for a in cs], context, free, None, None, None)
    team['boost'] = max(team['drivers'], key=base.get)
    team['expected_net'] = round(_value(team, base), 6)
    return team


def _regret(values, best, rule):
    gaps = [b - v for v, b in zip(values, best)]
    return max(gaps) if rule == 'max' else sum(gaps) / len(gaps)


def choose(policy, week, state, original, quote, prior, sprint):
    """Return one legal no-chip lineup dict in the same schema as portfolio55 rows."""
    params = PARAMS.get(policy)
    ds, cs = _market(week['drivers'], week['constructors'])
    listed = {a['code'] for a in ds + cs} & {q['code'] for q in quote}
    if params is None or not state['current'] or not set(state['current']) <= listed:
        return original
    free = state['free_transfers']
    context = State(tuple(state['current']), state['bank'], int(free == 3),
                    frozenset(state['used']), state['played'])
    scale = SPRINT_SCALE if sprint else 1.
    base = {a['code']: a['points'] for a in ds + cs}
    dform = _form(prior, [a['code'] for a in ds], params['short'])
    cform = _form(prior, [a['code'] for a in cs], params['long'])
    scenarios = [
        base,
        {**_scenario(ds, dform, params['weight'], 0., scale),
         **_scenario(cs, cform, params['weight'], 0., scale)},
        {**_scenario(ds, {}, 0., params['shrink'], scale),
         **_scenario(cs, {}, 0., params['shrink'], scale)},
    ]
    candidates = [original] + [_candidate(ds, cs, context, free, s, base) for s in scenarios]
    if any(c not in base for c in original['drivers'] + original['constructors'] + [original['boost']]):
        return original
    table = [[_value(t, s) for s in scenarios] for t in candidates]
    best = [max(col) for col in zip(*table)]
    regrets = [_regret(row, best, params['rule']) for row in table]
    pick = min(range(len(candidates)), key=lambda i: (round(regrets[i], 6), i))
    if pick == 0 or regrets[pick] > regrets[0] - EPS or candidates[pick] == original:
        return original
    return candidates[pick]