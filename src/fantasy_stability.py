"""Sensitivity of the same constrained Fantasy decision to Monte Carlo sampling."""
from __future__ import annotations

import hashlib
from io import BytesIO
from zipfile import BadZipFile

import numpy as np

from src.fantasy_draws import _asset_draws
from src.fantasy_team import pick_teams
from src.model_config import FANTASY_SCORING


def _market(projection):
    return [(kind, a['code'], a['team'], a['price'])
            for kind in ('drivers','constructors') for a in projection[kind]]


def _optimum(reference, points, plan, rules):
    drivers, teams = ([{**a, 'points': points[a['code']]} for a in reference[k]]
                      for k in ('drivers', 'constructors'))
    current = plan.get('current') or []
    pick, = pick_teams(drivers, teams, rules=rules, current=current, top=1,
                       budget=None if current else plan.get('budget'), bank=plan.get('bank'),
                       free_transfers=plan.get('free_transfers'), boost=plan.get('boost', True),
                       include=plan.get('include'), exclude=plan.get('exclude'))
    return {'assets':sorted(a['code'] for a in pick['drivers']+pick['constructors']),
            'boost':pick['boost'], 'transfer_penalty':pick['transfer_penalty']}


def _assess(reference, samples, pooled_points, plan, rules, method):
    rules = {**FANTASY_SCORING['team'], **(rules or {})}
    current = plan.get('current') or []
    held = plan.get('held_boost') if plan.get('boost', True) else None
    if len(set(current)) != len(current):
        raise ValueError('Duplicate held asset')
    if current and plan.get('boost', True) and (
            held not in current or held not in {a['code'] for a in reference['drivers']}):
        raise ValueError('A fixed held boost is required for Keep comparisons')
    pooled = _optimum(reference, pooled_points, plan, rules)
    choices = {seed:_optimum(reference, points, plan, rules) for seed, points in samples.items()}
    agreement = sum(team==pooled for team in choices.values())
    gains = []
    if current:
        def net(assets, boost, points):
            bonus = (rules['boost_multiplier']-1)*points[boost] if boost else 0
            return sum(points[c] for c in sorted(assets))+bonus
        # Compare the SAME pooled move to the actual held boost under every estimate.
        for points in samples.values():
            gains.append(net(pooled['assets'], pooled['boost'], points)+pooled['transfer_penalty']
                         -net(current, held, points))
    stable = agreement == len(samples)
    changed = bool(current and (sorted(current)!=pooled['assets'] or held!=pooled['boost']))
    return dict(method=method, batches=len(samples), agreement=agreement, stable=stable,
                roster_agreement=sum(c['assets']==pooled['assets'] for c in choices.values()),
                boost_agreement=sum(c['boost']==pooled['boost'] for c in choices.values()),
                pooled=pooled, choices=choices, min_gain=round(min(gains),4) if gains else None,
                max_gain=round(max(gains),4) if gains else None,
                review=bool(not stable or (changed and min(gains)<=0)))


def seed_stability(projections, plan, *, rules=None):
    """Optimise equal-weight mean projections, independent of outcomes. Keys are distinct seeds."""
    if len(projections)<2 or any(type(s) is not int or s<0 for s in projections):
        raise ValueError('At least two distinct integer seeds are required')
    reference = projections[min(projections)]
    identity = _market(reference)
    if (len(set(code for _,code,_,_ in identity))!=len(identity)
            or any(not np.isfinite(price) or price<=0 for _,_,_,price in identity)):
        raise ValueError('Invalid market identity or price')
    samples = {}
    for seed in sorted(projections):
        projection = projections[seed]
        if sorted(_market(projection))!=sorted(identity):
            raise ValueError('All seeds must use the same priced market')
        samples[seed] = {a['code']:float(a['points']) for a in projection['drivers']+projection['constructors']}
        if not np.isfinite(list(samples[seed].values())).all():
            raise ValueError('Invalid seed projection')
    pooled = {code:float(np.mean([s[code] for s in samples.values()])) for _,code,_,_ in identity}
    return _assess(reference,samples,pooled,plan,rules,'independent_seeds')


def batch_stability(path, checksum, projection, plan, *, n_sims=None, batches=5, rules=None):
    """Disjoint batches of a single frozen simulation. This does not supply independent seeds."""
    try:
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=checksum or type(batches) is not int or batches<2:
            return None
        with np.load(BytesIO(raw),allow_pickle=False) as saved:
            data = saved['driver_points']
            n = data.shape[1] if data.ndim==2 else 0
            if n<batches or (n_sims is not None and n_sims!=n):
                return None
            if (len(saved['drivers'])!=len(projection['drivers'])
                    or len(saved['constructors'])!=len(projection['constructors'])):
                return None
            drivers = _asset_draws(saved['drivers'],data,projection['drivers'],'code',n)
            teams = _asset_draws(saved['constructors'],saved['constructor_points'],
                                 projection['constructors'],'team',n)
        draws = {**drivers,**teams}
        identity = _market(projection)
        if (len(draws)!=len(identity) or len(teams)!=len({a['team'] for a in projection['constructors']})
                or any(not np.isfinite(price) or price<=0 for _,_,_,price in identity)):
            return None
        samples = {i:{c:float(v[idx].mean()) for c,v in draws.items()}
                   for i,idx in enumerate(np.array_split(np.arange(n),batches))}
        # Include every draw exactly once, even if the final batch is shorter.
        pooled = {a['code']:float(a['points']) for a in projection['drivers']+projection['constructors']}
        result = _assess(projection,samples,pooled,plan,rules,'split_batches')
        result.pop('choices')
        return {**result,'sample_size':n,'draws_sha256':checksum}
    except (BadZipFile, EOFError, KeyError, OSError, TypeError, ValueError):
        return None
