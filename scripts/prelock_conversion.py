"""Does a lower race loss coincide with a higher realised Fantasy score?"""
import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

KEY = ['year', 'round', 'event', 'format', 'timing', 'practice']
PAIR = ['control', 'combined']


def matched_events(race, fantasy):
    race = race[race.arm.isin(PAIR)].rename(columns={'stage': 'practice'})
    fantasy = fantasy[fantasy.arm.isin(PAIR)].copy()
    # SQ supplies Sprint grid evidence in Fantasy. GP pace still comes from FP1.
    fantasy['practice'] = fantasy.stage.replace({'SQ': 'FP1'})
    losses = race.pivot(index=KEY, columns='arm', values='loss')
    scores = fantasy.pivot(index=KEY + ['policy', 'seed'], columns='arm', values='net')
    if losses[PAIR].isna().any().any() or scores[PAIR].isna().any().any():
        raise ValueError('Unpaired scores')
    if set(scores.index.get_level_values('seed')) != {42, 123, 777}:
        raise ValueError('Unexpected simulation seeds')
    grouped = scores.groupby(level=KEY + ['policy'])
    if not grouped.size().eq(3).all():
        raise ValueError('Incomplete seed set')
    delta = grouped.mean()
    loss = (losses.control - losses.combined).rename('race_improvement')
    gain = (delta.combined - delta.control).rename('fantasy_gain')
    paired = gain.reset_index().merge(loss.reset_index(), on=KEY, how='inner', validate='many_to_one')
    if paired.empty:
        raise ValueError('No common weekends')
    paired['race_better'] = paired.race_improvement > 0
    return paired


def run(race, fantasy, output):
    files = [race / 'events.csv', fantasy / 'decisions.csv']
    paired = matched_events(*(pd.read_csv(path) for path in files))
    summary = paired.groupby(['timing', 'format', 'policy', 'race_better']).agg(
        weekends=('fantasy_gain', 'size'), mean_gain=('fantasy_gain', 'mean'),
        wins=('fantasy_gain', lambda s: (s > 0).sum()), losses=('fantasy_gain', lambda s: (s < 0).sum()))
    output.mkdir(parents=True, exist_ok=False)
    paired.to_csv(output / 'weekends.csv', index=False)
    summary.to_csv(output / 'summary.csv')
    sources = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in [*files, Path(__file__)]}
    (output / 'sources.json').write_text(json.dumps(sources, indent=2), encoding='utf8')
    print(summary.loc['timed'].round(2).to_string())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for label in ('race', 'fantasy', 'output'):
        parser.add_argument(label, type=Path)
    args = parser.parse_args()
    run(args.race, args.fantasy, args.output)
