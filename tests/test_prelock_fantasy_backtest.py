from pathlib import Path

import pytest

from scripts import prelock_fantasy_backtest as backtest


def ts(hour):
    return backtest.timestamp(f'2026-11-28T{hour:02}:00:00+00:00')


def test_final_checkpoint_selects_latest_verified_forecast_before_cutoff(monkeypatch):
    monkeypatch.setattr(backtest, '_lock', lambda root, context: ts(16))
    attempts = []

    def evaluate(root, path, index, *, packet, decision_at):
        attempts.append((path.stem, decision_at))
        if path.stem == 'invalid':
            raise ValueError('Bad packet')
        return {'forecast_job': path.stem}

    monkeypatch.setattr(backtest, 'evaluate', evaluate)
    candidates = {22: [(ts(12), Path('older.json'), {'context': {}}),
                       (ts(14), Path('eligible.json'), {'context': {}}),
                       (ts(15), Path('invalid.json'), {'context': {}}),
                       (ts(16), Path('late.json'), {'context': {}})]}
    records, skipped = backtest.final_comparisons(Path(), {}, candidates)
    cutoff = ts(16) - backtest.FINAL_DECISION_LEAD
    assert attempts == [('invalid', cutoff), ('eligible', cutoff)]
    assert records == [{'forecast_job': 'eligible'}]
    assert skipped[0]['reason'] == 'Bad packet'


def test_recent_form_excludes_target_and_late_corrections(monkeypatch):
    verified = []

    def eligible(_archive, candidates, *, status, year, round_number):
        stamp, name, _ = next(candidates)
        verified.append((round_number, name, stamp))
        return [{
            'race_start': '2026-11-15T00:00:00+00:00', 'is_active': 'True', 'asset_id': '1',
            'asset_type': 'driver', 'actual_points': 30, 'qualifying_points': 4, 'race_points': 10,
            'sprint_points': 16,
        }], {'captured_at': stamp.isoformat()}

    monkeypatch.setattr(backtest, 'capture', eligible)
    index = {20: [(ts(18), Path('late'), {}), (ts(15), Path('timely'), {})],
             21: [(ts(12), Path('target'), {})]}
    rows, evidence = backtest.recent_form(None, index, 2026, 21, ts(16), count=1)
    assert verified == [(20, Path('timely'), ts(15))]
    assert rows == [{('driver', '1'): 14}]
    assert evidence[0]['round'] == 20


def test_actual_lineup_counts_boost_penalty_and_regret():
    entry = {'drivers': ['A', 'B'], 'assets': ['A', 'B', 'C'], 'boost': 'B', 'transfer_penalty': -10}
    assert backtest.realised(entry, {'A': 25, 'B': 7, 'C': 15}, 2) == {
        'actual_net_points': 44, 'boost_actual_bonus': 7, 'boost_regret': 18}


def test_paired_points_separates_stages_and_held_teams_from_drafts():
    def row(round_number, stage, mode, points):
        return {'round': round_number, 'stage': stage, 'mode': mode,
                'policies': {name: {'actual_net_points': score} for name, score in points.items()}}

    fp2 = row(22, 'FP2', 'draft', {'fixed_grid': 133, 'practice_grid': 174})
    fp3 = row(22, 'FP3', 'draft', {'fixed_grid': 189, 'practice_grid': 189})
    held = row(23, 'FP3', 'held_team', {'fixed_grid': 234, 'practice_grid': 209, 'boxbox': 260})
    pairs = backtest.paired_points([fp2, fp3, held])
    assert [(p['checkpoint'], p['mode'], p['mean_net_points_difference'])
            for p in pairs if p['comparison'] == 'fixed_grid'] == [
                ('FP2', 'draft', 41), ('FP3', 'draft', 0), ('FP3', 'held_team', -25)]
    final = backtest.paired_points([fp3, held], final=True)
    assert all(p['checkpoint'] == 'final_prelock' and p['paired_races'] == 1 for p in final)
    boxbox, = [p for p in final if p['comparison'] == 'boxbox' and p['policy'] == 'practice_grid']
    assert boxbox['race_differences'] == [{'round': 23, 'net_points_difference': -51}]


def test_optimizer_respects_paid_transfer_cost():
    rules = {'drivers': 1, 'constructors': 1, 'boost_multiplier': 2, 'transfer_penalty': -10}
    plan = {'current': ['A', 'C'], 'bank': 0, 'free_transfers': 0, 'include': [], 'exclude': []}
    drivers = [{'code': 'A', 'price': 5, 'points': 12}, {'code': 'B', 'price': 5, 'points': 16}]
    teams = [{'code': 'C', 'price': 5, 'points': 10}]
    result = backtest.score_arm(drivers, teams, {'A': 11, 'B': 17, 'C': 11}, rules, plan)
    assert result['boost'] == 'A'
    assert result['actual_net_points'] == 33
    assert result['transfer_penalty'] == 0
def test_boxbox_pairing_uses_capture_time_and_official_roster(tmp_path):
    from scripts import prelock_fantasy_backtest as replay

    quote = [
        dict(asset_type='driver', code='ANT', name='Kimi Antonelli', event='Abu Dhabi Grand Prix',
             race_start='2026-12-06T17:00:00+04:00'),
        dict(asset_type='constructor', code='RBR', name='Red Bull Racing', event='Abu Dhabi Grand Prix',
             race_start='2026-12-06T17:00:00+04:00'),
    ]
    projection = dict(season=2026, race='Abu Dhabi Grand Prix', date='2026-12-06', round=25,
                      is_sprint_weekend=False, phase='pre_fp', generated_at='2026-12-04T12:00:00Z',
                      exported_at='2026-12-04T12:01:00Z', simulation_generated_at='2026-12-04T11:59:00Z',
                      drivers=[{'asset_id': 'ANT', 'expected_points': 30}],
                      constructors=[{'name': 'Red Bull', 'expected_points': 50}])
    folder = tmp_path / replay.BOXBOX_ARCHIVE / '2026_23'
    for hour, data in ((13, projection), (14, {**projection, 'drivers': []}),
                       (16, {**projection, 'drivers': [{'asset_id': 'ANT', 'expected_points': 99}]})):
        stamp = replay.timestamp(f'2026-12-04T{hour}:00:00Z')
        replay._publish(folder, stamp.strftime('%Y%m%dT%H%M%S%fZ'),
                        {'captured_at': stamp.isoformat(), 'source': replay.BOXBOX_SOURCE, 'projection': data})

    lock = replay.timestamp('2026-12-04T16:00:00Z')
    cutoff = replay.timestamp('2026-12-04T15:00:00Z')
    points, evidence = replay.boxbox_at(tmp_path, quote, 2026, 23, cutoff, lock)
    assert points == {'ANT': 30, 'RBR': 50}
    assert evidence['round'] == 25
    assert replay.boxbox_at(tmp_path, quote, 2026, 23, lock, lock)[0] == points
    too_early = replay.timestamp('2026-12-04T12:30:00Z')
    assert replay.boxbox_at(tmp_path, quote, 2026, 23, too_early, lock)[0] is None
