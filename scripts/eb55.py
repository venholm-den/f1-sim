"""Claude's empirical Bayes alternatives for untimed Fantasy weekends only."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
from statistics import mean, median, pvariance

from scripts import hybrid_dynamic as engine
from scripts.audit_fantasy_2026 import audit
from scripts.dynamic_sensitivity import ADAPTIVE, PIN
from scripts.fix_challenge import threshold

BASE = Path('outputs/fix_challenge/r2/replay.json')
BASE_PIN = '5bca8a168938b83ee011e279bd37c10825af59459f8e0f0aaa22f1a1fa355e2b'
POLICIES = ('eb_control', 'eb_plain', 'eb_robust', 'eb_season')


def mad_scale(values):
    mid = median(values)
    return 1.4826 * median(abs(x - mid) for x in values)


def fit(prices, samples, robust):
    """Fit price ridge with unpenalized intercept and optional Huber reweighting."""
    mass = {c: sum(w for w, y in pairs) for c, pairs in samples.items() if pairs}
    if len(mass) < 5:
        raise ValueError('Too few comparable assets for this F1 archive')
    centers = {c: sum(w*y for w, y in samples[c])/n for c, n in mass.items()}
    weights = dict.fromkeys(mass, 1.)
    for _ in range(15 if robust else 1):
        x = sum(prices[c]*w for c, w in weights.items()) / sum(weights.values())
        y = sum(centers[c]*w for c, w in weights.items()) / sum(weights.values())
        slope = sum(w*(prices[c]-x)*(centers[c]-y) for c, w in weights.items()) / (
            1 + sum(w*(prices[c]-x)**2 for c, w in weights.items()))
        prior = {c: y+slope*(price-x) for c, price in prices.items()}
        errors = {c: centers[c]-prior[c] for c in mass}
        scale = 1.345 * mad_scale(list(errors.values()))
        if scale < 1e-9:
            break
        weights = {c: min(1., scale/max(abs(e), 1e-9)) for c, e in errors.items()}
    sigma = sum(w*(value-centers[c])**2 for c in mass for w, value in samples[c])/sum(mass.values())
    tau = max(pvariance(errors.values()) - mean(sigma/n for n in mass.values()), .1*sigma, 1e-9)
    return prior, max(1., min(20., sigma/tau))


def posterior(prior, samples, k):
    return {c: (k*center + sum(w*y for w, y in samples[c])) /
            (k + sum(w for w, y in samples[c])) for c, center in prior.items()}


def project(policy, assets, history, sprint):
    year, rnd = assets[0]['season'], assets[0]['round']
    kind = assets[0]['asset_type']
    rows = [(age, a) for age, field in enumerate(reversed(history)) for a in field.values()
            if a['asset_type'] == kind]
    if any((a['season'], a['round']) >= (year, rnd) for _, a in rows):
        raise ValueError('History crosses lock')
    regular = [a['actual_points'] for _, a in rows if a['sprint_points'] is None]
    extra = [a['actual_points'] for _, a in rows if a['sprint_points'] is not None]
    factor = max(1., min(2., mean(extra)/mean(regular))) if extra and regular and mean(regular)>0 else 1.
    normalized = [(age, a, a['actual_points'] / (factor if a['sprint_points'] is not None else 1))
                  for age, a in rows]
    robust = policy == 'eb_robust'
    if robust:
        values = [v for _, _, v in normalized]
        mid, span = median(values), 2.5*mad_scale(values)
    prices = {a['code']: a['price'] for a in assets}
    ids = {a['asset_id']: a['code'] for a in assets}
    old, recent = ({c: [] for c in prices} for _ in range(2))
    half = 4 if policy == 'eb_plain' else 6
    for age, a, value in normalized:
        if a['asset_id'] not in ids:
            continue
        if robust:
            value = max(mid-span, min(mid+span, value))
        weight = .5**(age/half)
        bucket = recent if a['season'] == year else old
        if bucket is old and policy != 'eb_season':
            weight *= .5
        bucket[ids[a['asset_id']]].append((weight, value))
    if policy == 'eb_season':
        prior, k = fit(prices, old, False)
        result = posterior(posterior(prior, old, k), recent, 2*k)
    else:
        combined = {c: old[c]+recent[c] for c in prices}
        prior, k = fit(prices, combined, robust)
        result = posterior(prior, combined, k)
    return {c: v*(factor if sprint else 1) for c, v in result.items()}


def choose(policy, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner=None):
    if models is not None or policy == 'eb_control':
        return engine.choose('opening_3', state, boost, quote, prior, events, rnd, last, models, reference, rules)
    ref = engine.d.estimates(quote, prior, events[rnd])
    week = deepcopy(ref[0])
    for kind in ('driver', 'constructor'):
        pool = [a for a in quote if a['asset_type'] == kind]
        predicted = project(policy, pool, prior, events[rnd]['sprint'])
        for asset in week[kind+'s']:
            value = predicted[asset['code']]
            asset['points'] = .7*value+.3*asset['points'] if policy == 'eb_season' else value
    report = engine.hybrid_report(week, state, prior, last, ref)
    plan = engine.d.calendar(report, quote, prior, events, rnd, state, last)
    chip = plan['recommended']
    lineup = report['baseline'] if not chip else next(
        a['lineup'] for a in report['alternatives'] if a['chip'] == chip)
    return report, dict(plan=plan, lineup=lineup, source=policy, projection=week)


def season(year):
    return engine.replay(year, archive=ADAPTIVE, planners=dict.fromkeys(POLICIES),
                         chooser=choose, fix_threshold=lambda p,h,n: threshold('fix_buffer', h, n))


def run(output):
    if engine.u.digest(BASE) != BASE_PIN or engine.u.digest(ADAPTIVE/'forecasts.json') != PIN:
        raise ValueError('Input changed')
    with ProcessPoolExecutor(3) as pool:
        rows = [r for part in pool.map(season, (2026, 2025, 2024)) for r in part]
    control = [dict(r, policy='eb_control') for r in json.loads(BASE.read_bytes())['decisions']
               if r['policy']=='fix_buffer']
    if control != [r for r in rows if r['policy']=='eb_control']:
        raise ValueError('Control mismatch')
    for policy in POLICIES:
        path = [r for r in rows if r['policy']==policy]
        audit([r for r in path if r['year']==2026])
        print(policy, [sum(r['net'] for r in path if r['year']==yr) for yr in (2024,2025,2026)])
    output.mkdir(exist_ok=False, parents=True)
    (output/'replay.json').write_text(json.dumps(dict(activated=False, decisions=rows,
        baseline=BASE_PIN, forecasts=PIN), allow_nan=False, indent=2), encoding='utf8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    run(parser.parse_args().output)
