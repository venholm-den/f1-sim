"""Captain-style 2x boost selector for F1 Fantasy backtests.

select(policy, lineup, week, quote, prior, sprint) returns one lineup driver code.
Score = blend of the market projection (sprint-corrected) and an empirical-Bayes,
recency-weighted, MAD-winsorized history estimate, plus a robust upside term.
Uses only prior rows strictly before the quote's (season, round); no side effects.
"""
from statistics import median

PARAMS = {
    'boost_skill': dict(window=24, decay=.97, shrink=4., blend=.5, upside=.0, q=.75),
    'boost_category': dict(window=12, decay=.92, shrink=3., blend=.4, upside=.3, q=.75),
    'boost_form': dict(window=6, decay=.8, shrink=2., blend=.35, upside=.15, q=.8),
}


def _lock(quote):
    return min((a['season'], a['round']) for a in quote) if quote else (float('inf'), 0)


def _rows(prior, code, lock, window):
    return [f[code] for f in prior if code in f and (f[code]['season'], f[code]['round']) < lock][-window:]


def _winsor(values):
    if len(values) < 3:
        return list(values)
    mid = median(values)
    mad = median(abs(v - mid) for v in values) or 1.
    return [min(max(v, mid - 3 * mad), mid + 3 * mad) for v in values]


def _wmean(values, decay):
    weights = [decay ** (len(values) - 1 - i) for i in range(len(values))]
    return sum(w * v for w, v in zip(weights, values)) / sum(weights), sum(weights)


def _shrunk(values, decay, shrink, center):
    if not values:
        return center
    m, w = _wmean(_winsor(values), decay)
    return (w * m + shrink * center) / (w + shrink)


def _quantile(values, q):
    if not values:
        return 0.
    s = sorted(values)
    return s[min(len(s) - 1, int(q * (len(s) - 1) + .5))]


def _skill(r):
    return (r.get('race_points') or 0.) + (r.get('qualifying_points') or 0.)


def _field_centers(prior, lock, window):
    rows = [a for f in prior[-window:] for a in f.values()
            if a.get('asset_type') == 'driver' and a.get('qualifying_points') is not None and (a['season'], a['round']) < lock]
    skill = [_skill(a) for a in rows]
    spr = [a['sprint_points'] for a in rows if a.get('sprint_points') is not None]
    return (median(skill) if skill else 0.), (median(spr) if spr else 0.)


def _score(code, proj, rows, p, centers, sprint):
    skill_c, sprint_c = centers
    skills = [_skill(r) for r in rows]
    sprints = [r['sprint_points'] for r in rows if r.get('sprint_points') is not None]
    skill = _shrunk(skills, p['decay'], p['shrink'], skill_c)
    spr = _shrunk(sprints, p['decay'], p['shrink'], sprint_c)
    # Input projections already include the current weekend's sprint status.
    adjusted = proj
    history = skill + (spr if sprint else 0.)
    upside = max(0., _quantile(_winsor(skills), p['q']) - (median(skills) if skills else 0.))
    return (1 - p['blend']) * adjusted + p['blend'] * history + p['upside'] * upside


def select(policy, lineup, week, quote, prior, sprint):
    """Return the lineup driver code with the best robust boosted expectation."""
    p = PARAMS[policy]
    codes = list(lineup['drivers'] if isinstance(lineup, dict) else lineup)
    proj = {d['code']: float(d['points']) for d in week.get('drivers', [])}
    live = {a['code'] for a in quote if a.get('asset_type', 'driver') == 'driver'}
    pool = [c for c in codes if c in proj and (c in live or not live)] or codes
    if not pool:
        return None
    lock = _lock(quote)
    centers = _field_centers(prior, lock, p['window'])
    scores = {c: _score(c, proj.get(c, -1e4), _rows(prior, c, lock, p['window']), p, centers, bool(sprint))
              for c in pool}
    return max(pool, key=lambda c: (scores[c], proj.get(c, -1e4), c))