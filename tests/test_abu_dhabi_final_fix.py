from datetime import timedelta

import pandas as pd
import pytest

from scripts import abu_dhabi_final_fix as checker
from scripts.abu_dhabi_final_fix import decision, race_only_points


def test_final_fix_keeps_boost_on_replacement_and_obeys_bank():
    plan = {'team': 'backupteam12', 'available_chips': ['final_fix'],
            'drivers': list('ABCDE'), 'boost': 'A', 'bank': 2}
    prices = dict.fromkeys('ABCDEFG', 10)
    prices['F'] = 15
    prices['G'] = 12
    remaining = dict(zip('ABCDEFG', [10, 18, 20, 20, 20, 30, 14]))
    assert decision(plan, prices, remaining)['incoming'] == 'G'
    assert decision(plan, prices, remaining)['boost'] == 'G'
    remaining['G'] = 11
    assert decision(plan, prices, remaining) is None


@pytest.mark.parametrize(('boost', 'gain', 'next_boost'), [('AAA', 10.1, 'AAA'), ('HAM', 20.2, 'NOR')])
def test_final_fix_dutch_gp_regression_excludes_banked_points(boost, gain, next_boost):
    drivers = ['HAM', 'AAA', 'BBB', 'CCC', 'DDD']
    summary = pd.DataFrame({
        'avg_fantasy_points': [22.9, 40.0, 35, 35, 35, 35],
        'avg_quali_points': [3, 6, 0, 0, 0, 0],
        'avg_sprint_fantasy_points': [5, 9, 0, 0, 0, 0],
    }, index=['HAM', 'NOR', *drivers[1:]])
    plan = {'team': 'backupteam12', 'available_chips': ['final_fix'],
            'drivers': drivers, 'boost': boost, 'bank': 2}
    prices = dict.fromkeys(summary.index, 10)
    prices['NOR'] = 12
    remaining = race_only_points(summary)
    proposal = decision(plan, prices, remaining)
    assert (proposal['outgoing'], proposal['incoming'], proposal['boost']) == ('HAM', 'NOR', next_boost)
    assert proposal['expected_gain_remaining'] == pytest.approx(gain)


def test_standard_weekend_excludes_qualifying_points_without_sprint_column():
    summary = pd.DataFrame({'avg_fantasy_points': [22.9], 'avg_quali_points': [8]}, index=['HAM'])
    assert race_only_points(summary)['HAM'] == pytest.approx(14.9)


def test_final_fix_rejects_saved_forecast_when_fia_grid_changed(tmp_path, monkeypatch):
    now = checker.RACE - timedelta(hours=2)
    confirmed_at = checker.QUALI_END + timedelta(minutes=5)
    forecast = tmp_path / 'saved-q-run'
    frozen = forecast / 'frozen'
    frozen.mkdir(parents=True)
    (frozen / 'simulation_summary.csv').write_text(
        'Driver,avg_fantasy_points,avg_quali_points\nAAA,20,5\n', encoding='utf-8')
    ctx = {'year': checker.YEAR, 'event': checker.EVENT, 'session': 'Q'}
    monkeypatch.setattr(checker, 'capture_index', lambda *args: {})
    monkeypatch.setattr(checker, 'capture', lambda *args, **kwargs: ([], None))
    monkeypatch.setattr(checker, 'forecast_feed', lambda *args: {
        'runs': [{'context': ctx, 'id': str(forecast)}]})
    monkeypatch.setattr(checker, 'verified_snapshot', lambda *args: {
        'context': {**ctx, 'round': checker.ROUND, 'data_cutoff_utc': confirmed_at.isoformat()},
        'created_at_utc': confirmed_at.isoformat(), 'category': 'prospective'})
    calls = []

    def changed_grid(root, folder, context, *, cutoff):
        calls.append((root, folder, context['race_start_utc'], cutoff))
        return {'status': 'grid_update_available'}

    monkeypatch.setattr(checker, 'forecast_grid_status', changed_grid)
    with pytest.raises(ValueError, match='no usable current starting grid'):
        checker.build(tmp_path, now, {'confirmed_at': confirmed_at.isoformat()})
    assert calls == [(tmp_path, forecast, checker.RACE.isoformat(), now)]
