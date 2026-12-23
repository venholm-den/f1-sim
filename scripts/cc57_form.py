"""Form corrections for fallback projections on untimed weekends.

Learns persistent market mispricing from prior rounds only. Each prior round is
fitted cross-sectionally (per asset type and scoring component) as points
proportional to price; decayed residuals per asset are shrunk by effective
sample size and blended with a price-normalised team uplift, then capped and
added to the baseline projection. Sprint residuals only apply on Sprint weeks.
Pure functions: no I/O, no global state changes, no calendar constants.
"""
from math import exp, log

PARAMS = {
    'form_own': dict(half=4.0, team=0.25, k=4.0, gain=0.5, cap=4.0, comps=(1.0, 1.0, 0.0)),
    'form_team': dict(half=6.0, team=0.6, k=5.0, gain=0.5, cap=5.0, comps=(1.0, 1.0, 0.5)),
    'form_quali': dict(half=5.0, team=0.4, k=4.0, gain=0.6, cap=4.0, comps=(0.6, 1.5, 0.5)),
}
COMPONENTS = ('race_points', 'qualifying_points', 'sprint_points')
TYPES = ('driver', 'constructor')


def round_residuals(field, comps):
    """Weighted component residuals versus a price-proportional share of the round."""
    out = {}
    for kind in TYPES:
        rows = [r for r in field.values() if r.get('asset_type') == kind and (r.get('price') or 0) > 0]
        total = sum(r['price'] for r in rows)
        if not rows or total <= 0:
            continue
        for name, weight in zip(COMPONENTS, comps):
            values = [r.get(name) for r in rows]
            if not weight or all(v is None for v in values):
                continue
            rate = sum(v or 0 for v in values) / total
            for r, v in zip(rows, values):
                out[r['code']] = out.get(r['code'], 0.) + weight * ((v or 0) - rate * r['price'])
    return out


def before(field, cutoff):
    """True when every record in a prior field is strictly earlier than the quote."""
    return cutoff is None or all((r.get('season'), r.get('round')) < cutoff for r in field.values())


def form(prior, cutoff, p, sprint):
    """Return shrunk decayed residual per code and each code's latest team."""
    comps = p['comps'] if sprint else (*p['comps'][:2], 0.)
    decay = log(2) / p['half']
    fields = [f for f in prior if f and before(f, cutoff)]
    sums, weights, teams = {}, {}, {}
    for age, field in enumerate(reversed(fields)):
        w = exp(-decay * age)
        for code, res in round_residuals(field, comps).items():
            sums[code] = sums.get(code, 0.) + w * res
            weights[code] = weights.get(code, 0.) + w
        for code, r in field.items():
            teams.setdefault(code, r.get('team'))
    own = {c: sums[c] / (weights[c] + p['k']) for c in sums}
    return own, teams


def team_rates(own, teams, price):
    """Mean price-normalised residual of each team's current assets."""
    members = {}
    for code, team in teams.items():
        if team is not None and code in own and (price.get(code) or 0) > 0:
            members.setdefault(team, []).append(own[code] / price[code])
    return {t: sum(v) / len(v) for t, v in members.items()}


def project(policy, week, quote, prior, sprint):
    """Return a copy of week with form-corrected points for drivers and constructors."""
    p = PARAMS[policy] if isinstance(policy, str) else policy
    cutoff = (quote[0]['season'], quote[0]['round']) if quote else None
    own, teams = form(prior, cutoff, p, sprint)
    price = {a['code']: a['price'] for a in quote}
    rates = team_rates(own, teams, price)

    def revise(asset):
        code = asset['code']
        uplift = rates.get(teams.get(code), 0.) * asset['price']
        delta = p['gain'] * ((1 - p['team']) * own.get(code, 0.) + p['team'] * uplift)
        return dict(asset, points=asset['points'] + max(-p['cap'], min(p['cap'], delta)))

    return dict(week, drivers=[revise(a) for a in week['drivers']],
                constructors=[revise(a) for a in week['constructors']])