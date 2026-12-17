"""Paired offline factorial comparison of recent qualifying and retirement progress."""
import argparse
import json
from pathlib import Path

import fastf1
import pandas as pd

from scripts.prelock_archive import (build_driver_features, pace_error, quali_error, forecast as practice_forecast, recent_grid, session, digest, load_archive)
from scripts.prelock_intervals import paired_intervals
from src.feature_ablation_benchmark import evaluate_with_dnf
from src.simulate import simulate_races


def classification(arm):
    if arm in ('retirement', 'combined'):
        return 'completed_laps_v1'
    if arm in ('control', 'recent_q'):
        return 'legacy'
    raise ValueError('Unknown pre-lock arm')


def forecast(current, prior, venues, meta):
    key = meta['year'], meta['round']
    keys = [r.key for r in prior]
    if keys != sorted(set(keys)) or any(k >= key for k in keys):
        raise ValueError('Only distinct chronological earlier races are allowed')
    original, options = practice_forecast(current, prior, venues, meta)
    arms = {k: original[k] for k in ('control', 'recent_q', 'retirement')}
    arms['combined'] = recent_grid(arms['retirement'], prior, key)
    return arms, options




def score(arms, options, race, simulations):
    rows = []
    actual = race.sessions['R'].results
    observed = build_driver_features(race.sessions['R'].laps)
    for arm, frame in arms.items():
        pace = pace_error(frame, observed) if not observed.empty else None
        q = quali_error(frame, race.sessions.get('Q'))
        for seed in (42, 123, 777):
            summary, _, _ = simulate_races(frame, simulations, seed,
                                           retirement_classification=classification(arm), **options)
            metrics, _ = evaluate_with_dnf(summary, actual)
            rows.append(dict(arm=arm, seed=seed, q_mae=q, pace_mae=pace, **metrics))
    return rows


def validate_pairing(results, reference):
    keys = ['year', 'round', 'arm', 'seed']
    metrics = ['finish_mae', 'loss', 'dnf_brier', 'q_mae', 'pace_mae', 'win_brier', 'podium_brier']
    baseline = reference[reference.arm.isin(['control', 'recent_q', 'retirement'])]
    replayed = results[results.arm != 'combined']
    pd.testing.assert_frame_equal(replayed.set_index(keys)[metrics].sort_index(),
                                  baseline.set_index(keys)[metrics].sort_index(),
                                  check_exact=False, atol=1e-10, rtol=0)
    if results.duplicated(keys).any() or not results.groupby(['year', 'round', 'seed']).arm.nunique().eq(4).all():
        raise ValueError('Incomplete or duplicate arm pairing')


def run(workspace, reference, output):
    fastf1.Cache.offline_mode(True)
    source = reference / 'seeds.csv'
    baseline = pd.read_csv(source)
    episodes = baseline[(baseline.arm == 'control') & (baseline.seed == 42)]
    simulations = json.loads((reference / 'protocol.json').read_text())['simulations']
    races, venues, files, failures, audit = load_archive(workspace, range(2022, 2027))
    lookup = {race.key: race for race in races}
    sources = {row['path']: row['sha256'] for row in files}
    practice = {}
    for path in (workspace / 'data/historical_library').glob('*/detailed/*/session.json'):
        info = json.loads(path.read_text(encoding='utf8'))
        key = info['year'], info['round'], info['session']
        if key in practice:
            raise ValueError('Duplicate practice key')
        practice[key] = path
    rows = []
    labels = ['year', 'round', 'event', 'format', 'timing', 'stage', 'cutoff']
    for item in episodes[labels].to_dict('records'):
        year, rnd, stage = item['year'], item['round'], item['stage']
        race = lookup[year, rnd]
        path = practice[year, rnd, stage]
        sources[str(path)] = digest(path)
        current, timing = session(path, race.event, pd.Timestamp(item['cutoff']), sources)
        if timing != item['timing'] or race.event != item['event']:
            raise ValueError('Archive changed since reference study')
        prior = [r for r in races if r.key < race.key][-30:]
        meta = dict(year=year, round=rnd, session=stage, event=race.event)
        arms, options = forecast(current, prior, venues, meta)
        rows.extend({**item, **record} for record in score(arms, options, race, simulations))
        print(year, rnd, flush=True)
    results = pd.DataFrame(rows)
    validate_pairing(results, baseline)
    events = results.groupby(labels + ['arm'], as_index=False).mean(numeric_only=True).drop(columns='seed')
    output.mkdir(parents=True, exist_ok=False)
    results.to_csv(output / 'seeds.csv', index=False)
    events.to_csv(output / 'events.csv', index=False)
    for name, extra in [('summary', []), ('annual', ['year'])]:
        groups = events.groupby(['timing', 'format', *extra, 'arm'])
        table = groups[['q_mae', 'pace_mae', 'finish_mae', 'loss', 'win_brier', 'podium_brier',
                        'top10_brier', 'dnf_brier']].mean()
        table['races'] = groups.size()
        table['qualifying'] = groups.q_mae.count()
        table.to_csv(output / (name + '.csv'))
    contrasts = []
    for control in ('control', 'recent_q', 'retirement'):
        pair = events[events.arm.isin([control, 'combined'])].replace({'arm': {control: 'control'}})
        contrasts.append(paired_intervals(pair).assign(reference=control))
    pd.concat(contrasts).to_csv(output / 'intervals.csv', index=False)
    code = [Path(__file__), Path('scripts/prelock_archive.py'), Path('scripts/prelock_intervals.py'),
            Path('scripts/retirement_decision_study.py'), Path('scripts/expanded_history.py'),
            Path('scripts/benchmark_grid_influence.py'), *Path('src').glob('*.py')]
    protocol = dict(activated=False, simulations=simulations, seeds=[42,123,777], reference=str(source),
                    reference_hash=digest(source), sources=sources, failures=failures, q_audit=audit,
                    code={str(p): digest(p) for p in code})
    (output / 'protocol.json').write_text(json.dumps(protocol, indent=2), encoding='utf8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, required=True)
    parser.add_argument('--reference', type=Path, default=Path('outputs/prelock_archive/r2'))
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    run(args.workspace, args.reference, args.output)

