"""Matched pre-lock Fantasy decisions from identical simulation-control holdings."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
from statistics import mean

import numpy as np
import pandas as pd

from scripts.unified_replay import (
    active, archive, chip_strategy, digest, estimates, form, future_gains,
    outcomes, plan_calendar, read_market, settle,
)

ROOT = Path('outputs/direct_fantasy/r1')
ANCHOR = Path('outputs/unified_replay/r2/replay.json')
PIN = '5b6b830f1c8b8b01ca7b54857d240ab79b52d4900180bc9d818e1d6612eb47df'


def starts(rows, year):
    """Read only prior end states, restoring the previous boost after Limitless."""
    result, boost = {}, None
    for row in rows:
        if row['year'] != year or row['policy'] != 'control_3':
            continue
        if row['round'] != len(result) + 1:
            raise ValueError('Out-of-order control season')
        if row['chip'] != 'limitless':
            boost = row['lineup']['boost']
        if boost not in row['end']['current']:
            raise ValueError('Missing held boost')
        result[row['round']+1] = row['end'], boost
    return result


def score(pick, values):
    return sum(values[c] for c in pick['drivers'] + pick['constructors'] + [pick['boost']]) + pick['penalty']


def consensus(picks, forecasts):
    """Maximise the worse expected gain over Keep. Prefer Keep on ties."""
    def gain(pick):
        return min(score(pick, p) - score(picks['keep'], p) for p in forecasts)
    return max(('keep', 'form', 'direct'), key=lambda name: gain(picks[name]))


def attribution(pick, keep, actual):
    def delta(key):
        return sum(actual[c] for c in pick[key]) - sum(actual[c] for c in keep[key])
    return dict(driver=delta('drivers'), constructor=delta('constructors'),
                boost=actual[pick['boost']] - actual[keep['boost']], fee=pick['penalty'])


def decide(weeks, reference, state, boost, future, prior):
    base, residuals, _ = reference
    old = {a['code']:a['points'] for a in base['drivers'] + base['constructors']}
    keep = dict(boost=boost, penalty=0, **{
        k: [a['code'] for a in base[k] if a['code'] in state['current']]
        for k in ('drivers', 'constructors')})
    if len(keep['drivers']) != 5 or len(keep['constructors']) != 2 or boost not in keep['drivers']:
        raise ValueError('Cannot hold team')
    picks, reports, chips, forecasts = {'keep':keep}, {}, {}, []
    for name, week in weeks.items():
        points = {a['code']:a['points'] for a in week['drivers'] + week['constructors']}
        forecasts.append(points)
        draws = {c:[x-old[c]+points[c] for x in values] for c, values in residuals.items()}
        clip = {c:max(0., points[c]+mean([0.] + [r[c]['protection'] for r in prior[-12:] if c in r]))
                for c in points}
        report = chip_strategy(week, **state, draws=draws, clipped=clip)
        reports[name] = report
        picks[name] = report['baseline']
        chips[name] = plan_calendar(report, future)['recommended']
    winner = consensus(picks, forecasts)
    picks['consensus'] = picks[winner]
    # The agreement rule defers the chip unless both calendars agree.
    chips['consensus'] = chips['form'] if chips['form'] == chips['direct'] else None
    return picks, reports, chips, winner


def evaluate(decision, result):
    picks, reports, chips, winner = decision
    actual = {c:a['actual_points'] for c,a in result.items()}
    protected = {c:a['actual_points']+a['protection'] for c,a in result.items()}
    keep = score(picks['keep'], actual)
    for name, pick in picks.items():
        plain = score(pick, actual)
        chip = chips.get(name)
        source = winner if name == 'consensus' else name
        # In agreement rounds, Keep has no chip-specific lineup. Use form.
        report = reports['form' if source == 'keep' else source]
        net = settle(report, chip, actual, no_negative=protected)['net'] if chip else plain
        # Cross-score every timing decision with the SAME direct lineup engine.
        timing = settle(reports['direct'], chip, actual, no_negative=protected)['net']
        selected = next((a['lineup'] for a in report['alternatives'] if a['chip'] == chip), pick)
        parts = attribution(pick, picks['keep'], actual)
        if sum(parts.values()) != plain - keep:
            raise ValueError('Attribution mismatch')
        yield dict(policy=name, source=source, plain=plain, vs_keep=plain-keep, **parts,
                   chip=chip, chip_lineup=json.dumps(selected) if chip else None,
                   chip_gain=net-plain, net=net, timing_only=timing-score(picks['direct'], actual),
                   assets=' '.join(pick['drivers']+pick['constructors']), double=pick['boost'])


def replay(year):
    evidence, sources = archive(ROOT)
    if digest(ANCHOR) != PIN:
        raise ValueError('Control archive mismatch')
    control = json.loads(ANCHOR.read_text())
    opening = starts(control['decisions'], year)
    data, market, source = read_market(Path.cwd(), year)
    previous, old, before = read_market(Path.cwd(), year-1)
    if source != sources[str(year)] or before != sources[str(year-1)] or sources != control['sources']:
        raise ValueError('Market changed')
    prior = [outcomes(previous, n, active(old[n])) for n in sorted(old)]
    events = {int(e['roundNumber']):{k:e[k] for k in ('name','sprint')} for e in data['races']}
    rows, excluded = [], []
    for rnd, event in sorted(events.items()):
        field = active(market[rnd])
        item = evidence.get((year, rnd))
        quote = [{k:a[k] for k in ('season','round','asset_id','asset_type','code','price')} for a in field]
        info = dict(year=year, round=rnd, event=event['name'], sprint=event['sprint'])
        result = None
        if item and item['timing'] == 'timed':
            if rnd == 1:
                excluded.append(dict(info, reason='initial draft'))
            else:
                state, boost = opening[rnd]
                if set(state['current']) - {a['code'] for a in quote}:
                    excluded.append(dict(info, reason='inactive holding'))
                else:
                    history = [a for r in prior for a in r.values()]
                    direct = estimates(quote, history, [event], item, arms=('direct',))['direct'][0]
                    reference = form(quote, prior, event)
                    future = future_gains(quote, prior, events, rnd, reference[0])
                    decision = decide(dict(form=reference[0], direct=direct), reference, state, boost, future, prior)
                    result = outcomes(data, rnd, field)
                    rows.extend(dict(info, start=json.dumps(state), held_boost=boost, **row)
                                for row in evaluate(decision, result))
        prior.append(result or outcomes(data, rnd, field))
    return rows, excluded


def summarize(frame):
    groups = []
    for label, part in [('All', frame), ('Sprint', frame[frame.sprint]), ('Standard', frame[~frame.sprint])]:
        by_lock = part.pivot(index=['year','round'], columns='policy', values='plain')
        if by_lock.isna().any().any() or set(by_lock) != {'keep','direct','form','consensus'}:
            raise ValueError('Incomplete pairs')
        for policy, group in part.groupby('policy'):
            row = group[['plain','vs_keep','driver','constructor','boost','fee','chip_gain','net','timing_only']].mean().to_dict()
            idx = np.random.default_rng(20261218).integers(len(group), size=(10000, len(group)))
            for baseline in ('keep','form','direct'):
                diff = (by_lock[policy]-by_lock[baseline]).to_numpy()
                lo, hi = np.quantile(diff[idx].mean(axis=1), [.025,.975])
                row.update({f'vs_{baseline}':diff.mean(), f'{baseline}_lo':lo, f'{baseline}_hi':hi})
            groups.append(dict(format=label, policy=policy, locks=len(group), plays=group.chip.count(), **row))
    return pd.DataFrame(groups)


def run(output):
    with ProcessPoolExecutor(3) as pool:
        seasons = list(pool.map(replay, (2024, 2025, 2026)))
    frame = pd.DataFrame([row for rows, _ in seasons for row in rows])
    summary = summarize(frame)
    protocol = dict(activated=False, anchor=PIN, forecasts=digest(ROOT/'forecasts.json'),
                    script=digest(Path(__file__)), excluded=[e for _, exclusions in seasons for e in exclusions])
    output.mkdir(parents=True, exist_ok=False)
    frame.to_csv(output/'decisions.csv', index=False)
    summary.to_csv(output/'summary.csv', index=False)
    (output/'protocol.json').write_text(json.dumps(protocol, indent=2))
    print(summary.round(2).to_string(index=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    run(parser.parse_args().output)
