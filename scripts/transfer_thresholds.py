"""Offline transfer thresholds on matched reconstructed Fantasy history."""
import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path

import pandas as pd

POLICIES = ('Free transfers', 'Paid transfers allowed')
MARGINS = (0, 10, 20, 40, 60)
KEYS = ['timing', 'format', 'policy']


def load_runs(root):
    evidence = json.loads((root / 'evidence.json').read_text(encoding='utf8'))
    runs, hashes = [], {}
    for seed, folder in [(42, 'check01'), (123, 'seed123'), (777, 'seed777')]:
        raw = (root / folder / 'report.json').read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        expected = [v for k, v in evidence['outputs'].items()
                    if k.replace(chr(92), '/').endswith(f'/{folder}/report.json')]
        if expected != [digest]:
            raise ValueError(f'Unverified report for seed {seed}')
        report = json.loads(raw)
        if report.pop('seed') != seed or report['activated']:
            raise ValueError('Unexpected seed or live data')
        weekends = report.pop('weekends')
        lineups = [w.pop('lineups') for w in weekends]
        if runs and (report != metadata or weekends != cohort):
            raise ValueError('Historical inputs or held teams differ across seeds')
        metadata, cohort = report, weekends
        hashes[seed] = digest
        runs.append(lineups)
    if len({(w['year'], w['round']) for w in cohort}) != len(cohort):
        raise ValueError('Duplicate weekend')
    return cohort, runs, hashes


def identity(row):
    return tuple(sorted(row['assets'])), row['boost']


def select(picks, keeps, votes, margin):
    """Choose by forecasts only. One vote means the designated primary seed."""
    support = defaultdict(list)
    for i, (pick, keep) in enumerate(zip(picks, keeps, strict=True)):
        if votes == 1 and i:
            break
        gain = round(pick['projected'] - keep['projected'], 2)
        if gain >= margin and identity(pick) != identity(keep):
            support[identity(pick)].append(i)
    return next((ids[0] for ids in support.values() if len(ids) >= votes), None)


def compare(rows):
    tables = [{r['policy']: r for r in seed} for seed in rows]
    keeps = [t['Keep'] for t in tables]
    if len({(identity(k), k['points']) for k in keeps}) != 1:
        raise ValueError('Different Keep teams or outcomes')
    for policy in POLICIES:
        picks = [t[policy] for t in tables]
        outcomes = {}
        for p, k in zip(picks, keeps, strict=True):
            delta = round(p['points'] - k['points'], 2)
            if outcomes.setdefault(identity(p), delta) != delta or delta != p['gain']:
                raise ValueError('Inconsistent realised gain')
        yield dict(policy=policy, votes=0, margin=0, acted=False, gain=0)
        for votes in (1, 2, 3):
            for margin in MARGINS:
                idx = select(picks, keeps, votes, margin)
                yield dict(policy=policy, votes=votes, margin=margin, acted=idx is not None,
                           gain=0 if idx is None else outcomes[identity(picks[idx])])


def summarize(frame):
    grid = frame.groupby(KEYS + ['split', 'votes', 'margin'], as_index=False).agg(
        weekends=('gain', 'size'), actions=('acted', 'sum'), mean=('gain', 'mean'),
        total=('gain', 'sum'), worst=('gain', 'min'), wins=('gain', lambda s: (s > 0).sum()))
    dev = grid[(grid.split == 'development') & (grid.timing == 'timed')]
    # Tie-break on fewer changes, then Keep, then higher agreement and gain requirements.
    winners = dev.assign(keep=dev.votes.eq(0)).sort_values(
        ['total', 'actions', 'keep', 'votes', 'margin'],
        ascending=[False, True, False, False, False]).drop_duplicates(KEYS)
    winners = winners[KEYS + ['votes', 'margin']].assign(selected=True)
    result = grid.merge(winners, on=KEYS + ['votes', 'margin'], how='left')
    result['selected'] = result.selected.eq(True)
    return result


def run(root, output):
    cohort, runs, hashes = load_runs(root)
    records = []
    for i, weekend in enumerate(cohort):
        if weekend['year'] not in (2024, 2025, 2026):
            raise ValueError('Unexpected season for fixed evaluation split')
        context = {k: weekend[k] for k in ('year', 'round', 'event', 'stage', 'format', 'timing')}
        context['split'] = 'development' if weekend['year'] < 2026 else 'evaluation'
        records.extend({**context, **row} for row in compare([r[i] for r in runs]))
    decisions = pd.DataFrame(records)
    summary = summarize(decisions)
    output.mkdir(parents=True, exist_ok=False)
    decisions.to_csv(output / 'decisions.csv', index=False)
    summary.to_csv(output / 'summary.csv', index=False)
    manifest = dict(report_sha256=hashes, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                    development=[2024, 2025], evaluation=[2026], margins=MARGINS, activated=False)
    (output / 'protocol.json').write_text(json.dumps(manifest, indent=2), encoding='utf8')
    print(summary[summary.selected].round(2).to_string(index=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    run(args.root, args.output)

