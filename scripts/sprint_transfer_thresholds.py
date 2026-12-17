"""Evaluate a chance-to-beat-Keep filter on chronological Sprint Fantasy replays."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from src.app_services.beta import digest, dump_new
from src.app_services.fantasy_decisions import FREE, KEEP, PAID_ALLOWED
from src.fantasy_market import number


THRESHOLDS = (0., .50, .55, .60, .65, .70, .75, .80, .85, .90, .95, .975, .99, 1., None)
FREE_TRANSFERS = 2


def choose_lineup(keep, options, minimum):
    """Choose among the displayed options using the forecast alone."""
    if minimum is None:
        return keep
    eligible = [row for row in options if row['projected'] > keep['projected'] and row['win_chance'] >= minimum]
    return max(eligible, key=lambda row: (row['projected'], row['transfer_penalty'], -row['transfers']),
               default=keep)


def load_weeks(report, stage):
    if not report.get('keep_chances'):
        raise ValueError('Run the Sprint backtest with --keep-chances first.')
    entries = []
    for weekend in report['weekends']:
        candidates = [row for row in weekend['lineups']
                      if row['stage'] == stage and row['free_transfers'] == FREE_TRANSFERS]
        lineups = {row['policy']: row for row in candidates}
        if len(candidates) != 3 or set(lineups) != {KEEP, FREE, PAID_ALLOWED}:
            raise ValueError(f'{weekend["event"]} does not have all three lineup options.')
        options = [lineups[FREE], lineups[PAID_ALLOWED]]
        if any((chance := number(row.get('win_chance'))) is None or not 0 <= chance <= 1 for row in options):
            raise ValueError(f'{weekend["event"]} has invalid paired win chances.')
        entries.append({'year': weekend['year'], 'round': weekend['round'], 'event': weekend['event'],
                        'keep': lineups[KEEP], 'options': options})
    identities = [(row['year'], row['round']) for row in entries]
    if not entries or len(identities) != len(set(identities)):
        raise ValueError('The replay must contain distinct Sprint weekends.')
    return sorted(entries, key=lambda row: (row['year'], row['round']))


def score_filter(weeks, minimum):
    rows = []
    for week in weeks:
        keep, options = week['keep'], week['options']
        selected = choose_lineup(keep, options, minimum)
        unfiltered = choose_lineup(keep, options, 0.)
        rows.append({**{key: week[key] for key in ('year', 'round', 'event')},
                     'filter': label(minimum), 'choice': selected['policy'], 'lineup': selected['assets'],
                     'boost': selected['boost'], 'transfers': selected['transfers'],
                     'transfer_penalty': selected['transfer_penalty'],
                     'win_chance': selected.get('win_chance'),
                     'expected_gain_vs_keep': round(selected['projected'] - keep['projected'], 2),
                     'actual_net': selected['points'], 'keep_net': keep['points'], 'unfiltered_net': unfiltered['points'],
                     'net_vs_keep': round(selected['points'] - keep['points'], 2),
                     'net_vs_unfiltered': round(selected['points'] - unfiltered['points'], 2)})
    return rows


def label(threshold):
    if threshold is None:
        return 'Always Keep'
    if threshold == 0:
        return 'No chance filter'
    return f'{threshold:.1%}'.replace('.0%', '%')


def summarize_choices(rows):
    outcomes = [row['net_vs_keep'] for row in rows]
    return {'weekends': len(rows), 'actual_net': round(sum(row['actual_net'] for row in rows), 2),
            'net_vs_keep': round(sum(outcomes), 2),
            'net_vs_unfiltered': round(sum(row['net_vs_unfiltered'] for row in rows), 2),
            'transferred_weekends': sum(row['transfers'] > 0 for row in rows),
            'paid_weekends': sum(row['transfer_penalty'] < 0 for row in rows),
            'boost_only_weekends': sum(row['transfers'] == 0 and row['choice'] != KEEP for row in rows),
            'transfer_penalties': round(sum(row['transfer_penalty'] for row in rows), 2),
            'wins_vs_keep': sum(value > 0 for value in outcomes), 'ties_vs_keep': sum(value == 0 for value in outcomes),
            'losses_vs_keep': sum(value < 0 for value in outcomes)}


def fit_threshold(weeks):
    """Maximize realized net points on development weeks, with a conservative tie-break."""
    # The thresholds are ordered from least to most restrictive.
    return max(reversed(THRESHOLDS), key=lambda minimum: summarize_choices(score_filter(weeks, minimum))['net_vs_keep'])


def evaluate(reports):
    first = reports[0]
    if any(report['simulations_per_arm'] != first['simulations_per_arm'] for report in reports):
        raise ValueError('The seed repeats must use the same simulation count.')
    if len({report['seed'] for report in reports}) != len(reports):
        raise ValueError('Supply distinct simulation seeds.')
    outputs = []
    sweep = []
    selections = []
    for stage in ('SQ', 'FP1'):
        primary = load_weeks(first, stage)
        years = sorted({row['year'] for row in primary})
        if len(years) < 2:
            raise ValueError('At least two seasons are required for chronological validation.')
        fitted = {year: fit_threshold([row for row in primary if row['year'] < year]) for year in years[1:]}
        holdout_year = years[-1]
        for report in reports:
            weeks = load_weeks(report, stage)
            if [(w['year'], w['round']) for w in weeks] != [(w['year'], w['round']) for w in primary]:
                raise ValueError('The simulation seeds cover different Sprint weekends.')
            groups = {'development': [w for w in weeks if w['year'] < holdout_year],
                      'later_season': [w for w in weeks if w['year'] == holdout_year], 'all': weeks}
            for cohort, group in groups.items():
                for minimum in THRESHOLDS:
                    sweep.append({'stage': stage, 'seed': report['seed'], 'cohort': cohort,
                                  'filter': label(minimum), 'threshold': minimum,
                                  **summarize_choices(score_filter(group, minimum))})
            evaluation = []
            for year, minimum in fitted.items():
                year_choices = score_filter([row for row in weeks if row['year'] == year], minimum)
                evaluation.extend(year_choices)
                selections.extend({'stage': stage, 'seed': report['seed'], **row} for row in year_choices)
            outputs.append({'stage': stage, 'seed': report['seed'], 'selection_seed': first['seed'],
                            'later_season': holdout_year, 'selected_filter': label(fitted[holdout_year]),
                            'selected_threshold': fitted[holdout_year],
                            'walk_forward_filters': {year: label(value) for year, value in fitted.items()},
                            'later_season_result': summarize_choices([w for w in evaluation if w['year'] == holdout_year]),
                            'walk_forward_result': summarize_choices(evaluation)})
    return outputs, sweep, selections


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('replays', type=Path, nargs='+', help='Sprint backtest report JSON files, selection seed first.')
    parser.add_argument('--output', type=Path, required=True, help='A new directory for threshold results.')
    args = parser.parse_args()
    reports = [json.loads(path.read_text(encoding='utf-8')) for path in args.replays]
    choices, sweep, selections = evaluate(reports)
    args.output.mkdir(parents=True)
    dump_new(args.output/'report.json', {
        'method': 'Best expected net lineup among the available options meeting the paired win chance, else Keep',
        'free_transfers': FREE_TRANSFERS, 'simulations_per_arm': reports[0]['simulations_per_arm'],
        'inputs': [{'path': str(path), 'sha256': digest(path), 'seed': report['seed']}
                   for path, report in zip(args.replays, reports)],
        'script_sha256': digest(__file__),
        'thresholds': list(THRESHOLDS), 'chronological_results': choices, 'sweep': sweep,
    })
    pd.DataFrame(sweep).to_csv(args.output/'threshold_sweep.csv', index=False)
    pd.DataFrame(selections).to_csv(args.output/'walk_forward_decisions.csv', index=False)
    for row in choices:
        print(f'{row["stage"]} seed {row["seed"]}: {row["selected_filter"]} for {row["later_season"]}, '
              f'{row["later_season_result"]["net_vs_keep"]:+.1f} pts vs Keep; '
              f'{row["walk_forward_result"]["net_vs_keep"]:+.1f} pts walk-forward vs Keep.')


if __name__ == '__main__':
    main()
