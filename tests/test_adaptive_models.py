import pandas as pd
import pytest

from scripts.adaptive_models import choose, replay


def sample():
    return pd.DataFrame([
        dict(year=2024, round=n, event='Japanese Grand Prix', format='Standard',
             timing='timed', stage='FP3', arm=arm, net=points, vs_keep=0)
        for n in range(1, 6) for arm, points in [('control', 10), ('combined', 11)]
    ])


def selected(frame):
    return [r['arm'] for r in replay(frame, 'Best draft') if r['selector'] == 'adaptive']


def test_cutoff_and_chronological_sort():
    rows = sample()
    rows.loc[(rows['round'] == 4) & (rows.arm == 'combined'), 'net'] = -100
    assert selected(rows.iloc[::-1]) == ['control']*3 + ['combined', 'control']


def test_untimed_results_cannot_train_timed_policy():
    rows = sample()
    rows.loc[rows['round'] < 4, 'timing'] = 'stage_only'
    assert selected(rows) == ['control']*5


def test_venue_history_can_override_format_prior():
    history = [('Standard', 'spa', 1)] * 3 + [('Sprint', 'monza', -5)]
    choices, evidence = choose(history, 'Standard', 'monza')
    assert choices == dict(format_only='combined', adaptive='control')
    assert evidence['prior_venue'] == 1
    assert choose(history, 'Sprint', 'spa')[0]['adaptive'] == 'control'


def test_invalid_pairs_fail_closed():
    rows = sample()
    for bad in (rows.iloc[:-1], pd.concat([rows, rows.iloc[:1]])):
        with pytest.raises(ValueError, match='matched'):
            selected(bad)


def test_circuit_renames_and_relocation():
    rows = sample()
    rows['event'] = 'Spanish Grand Prix'
    rows.loc[rows['round'] >= 4, 'year'] = 2026
    rows.loc[rows['round'] == 4, 'event'] = 'Barcelona Grand Prix'
    results = [r for r in replay(rows, 'Best draft') if r['selector'] == 'adaptive']
    assert results[-2]['prior_venue'] == 3
    assert results[-1]['prior_venue'] == 0
