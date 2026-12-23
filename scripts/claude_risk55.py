"""Claude Code downside and team exposure tests on ordinary fallback weekends.

Use 12 prior rounds to propose less risky lineups. Rank by expected net less
a weighted shortfall in the worst quarter of joint outcomes and/or a penalty
for duplicate team exposure. Keep the original on ties. Timing, chip and
transfer rules are unchanged. A changed portfolio can affect later choices.
"""
from collections import Counter
from math import sqrt
from statistics import mean

from scripts import hybrid_dynamic as engine
from src.fantasy_chip_strategy import State, _lineup, _market

# Tail weight per point of worst-quartile shortfall, crowding points per extra teammate,
# and the semideviation shading strengths used to build candidate lineups.
PARAMS = {'cc_tail': (0.25, 0., (0.5, 1.)), 'cc_team': (0., 2., (0.5,)),
          'cc_blend': (0.15, 1., (0.5, 1.))}
POLICIES = tuple(PARAMS)
DEPTH = 12


def semideviation(prior, code):
    xs = [r[code]['actual_points'] for r in prior[-DEPTH:] if code in r]
    if len(xs) < 3:
        return 0.
    m = mean(xs)
    return sqrt(mean(min(0., x - m) ** 2 for x in xs))


def tail(team, prior):
    assets = team['drivers'] + team['constructors']
    rounds = [r for r in prior[-DEPTH:] if all(c in r for c in assets)]
    if len(rounds) < 4:
        return 0.
    sums = sorted(sum(r[c]['actual_points'] for c in assets) + r[team['boost']]['actual_points']
                  for r in rounds)
    return mean(sums) - mean(sums[:max(1, len(sums) // 4)])


def crowding(team, owner):
    counts = Counter(owner.get(c, c) for c in team['drivers'] + team['constructors'])
    return sum(n - 1 for n in counts.values())


def objective(team, scores, prior, owner, wt, wc):
    net = sum(scores[c] for c in team['drivers'] + team['constructors'])
    net += scores[team['boost']] + team.get('penalty', 0.)
    risk = (wt * tail(team, prior) if wt else 0.) + (wc * crowding(team, owner) if wc else 0.)
    return round(net - risk, 6)


def choose(policy, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner=None):
    if policy not in PARAMS:
        raise ValueError(f'Unknown policy {policy}')
    report, row = engine.choose('opening_3', state, boost, quote, prior, events, rnd, last,
                                models, reference, rules)
    current = state['current']
    if (models is not None or row['plan']['recommended'] or state['rounds_left'] == 1
            or not current or set(current) - {a['code'] for a in quote}):
        return report, row
    wt, wc, tilts = PARAMS[policy]
    week = engine.d.estimates(quote, prior, {k: events[rnd][k] for k in ('name', 'sprint')})[0]
    ds, cs = _market(week['drivers'], week['constructors'])
    scores = {a['code']: a['points'] for a in ds + cs}
    original = row['lineup']
    if any(c not in scores for c in original['drivers'] + original['constructors']):
        return report, row
    owner = {c: a['team'] for r in prior[-DEPTH:] for c, a in r.items() if a.get('team')}
    risk = {c: semideviation(prior, c) for c in scores}
    free = state['free_transfers']
    context = State(tuple(current), state['bank'], int(free == 3), frozenset(state['used']), state['played'])
    options = [original]
    for k in tilts:
        extra = dict.fromkeys(scores, 0.)
        for _ in range(2 if wc else 1):
            def shade(group):
                return [dict(a, points=a['points'] - k * risk[a['code']] - extra[a['code']]) for a in group]
            team = _lineup(shade(ds), shade(cs), context, free, None, None, None)
            team.update(boost=max(team['drivers'], key=scores.get),
                        penalty=-10 * max(0, team['transfers'] - free),
                        next_free=2 + int(team['transfers'] < free))
            team['expected_net'] = objective(team, scores, prior, owner, 0, 0)
            options.append(team)
            assets = team['drivers'] + team['constructors']
            counts = Counter(owner.get(c, c) for c in assets)
            for c in assets:
                if counts[owner.get(c, c)] > 1:
                    extra[c] += wc
    best = max(options, key=lambda t: objective(t, scores, prior, owner, wt, wc))
    if best is not original and best != original:
        report = dict(report, baseline=best)
        row = dict(row, source='risk', lineup=best, replaced_source=row['source'])
        if 'rolling_steps' in row:
            row['previous_steps'] = row.pop('rolling_steps')
    return report, row