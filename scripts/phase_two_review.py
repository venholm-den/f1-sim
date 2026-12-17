"""Pair every inspected pre-lock experiment against the same stage and seed."""
import argparse
from pathlib import Path

import pandas as pd

from scripts.phase_two_prelock import CARD, read

METRICS = ['actual_net_points', 'driver_points_mae', 'constructor_points_mae', 'finish_mae',
           'rps', 'threshold_rps', 'win_brier', 'podium_brier', 'top10_brier', 'dnf_brier']


def review(rows, weekends):
    keys = ['round', 'stage', 'job', 'seed']
    if rows.duplicated(keys + ['arm']).any():
        raise ValueError('Duplicate experiment')
    control = rows[rows.arm == 'fixed']
    candidates = rows[rows.arm != 'fixed']
    matched = candidates.merge(control[keys + METRICS], on=keys, how='left',
                               validate='many_to_one', suffixes=('', '_control'))
    if matched.actual_net_points_control.isna().any():
        raise ValueError('Unpaired experiment')
    for metric in METRICS:
        matched[metric + '_delta'] = matched[metric] - matched[metric + '_control']
    status = {w['round']: w['market_status'] for w in weekends}
    matched['market'] = matched['round'].map(status)
    matched['mode'] = matched['round'].map({w['round']:w['decisions'][0]['mode']
                                            for w in weekends if w['decisions']})
    if matched[['mode','market']].isna().any().any():
        raise ValueError('Unknown market or team mode')
    dims = ['market','mode','stage','arm']
    per_event = matched.groupby(dims + ['round'], as_index=False).agg(
        seeds=('seed','size'), worst_seed=('actual_net_points_delta','min'),
        best_seed=('actual_net_points_delta','max'),
        **{k:(k,'mean') for metric in METRICS for k in (metric,metric+'_control',metric+'_delta')})
    if not per_event.seeds.eq(control.seed.nunique()).all():
        raise ValueError('Incomplete seed coverage')
    summary = per_event.groupby(dims,as_index=False).agg(
        weekends=('round','size'), scored_races=('rps_delta','count'),
        **{k:(k,'mean') for metric in METRICS for k in (metric,metric+'_control',metric+'_delta')})
    return per_event, summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    args = parser.parse_args()
    events, summary = review(pd.read_csv(args.folder/'scores.csv'),read(CARD)['weekends'])
    events.to_csv(args.folder/'paired_weekends.csv',index=False,mode='x')
    summary.to_csv(args.folder/'paired_summary.csv',index=False,mode='x')
    print(summary[['market','stage','arm','weekends','scored_races','actual_net_points_delta',
                   'driver_points_mae_delta','rps_delta','threshold_rps_delta']].round(5).to_string(index=False))
