from datetime import datetime, timedelta, timezone
import json
import os

import pytest

from scripts import fantasy_season_scorecard as scorecard
from src.app_services.fantasy_decisions import season_evidence


def test_replay_uses_timely_secondary_forecast_and_preserves_unpaired_draft(tmp_path, monkeypatch):
    lock = datetime(2026, 12, 5, 14, tzinfo=timezone.utc)
    cutoff = lock - timedelta(minutes=15)
    race_start = lock + timedelta(days=1)
    context = {'year': 2026, 'round': 23, 'event': 'Abu Dhabi Grand Prix'}
    market = [{'asset_type': 'driver' if i < 5 else 'constructor', 'asset_id': str(i),
               'code': f'A{i}', 'is_active': 'true', 'price': '10', 'actual_points': str(i + 1)}
              for i in range(7)]
    prices = cutoff - timedelta(minutes=10)
    results = race_start + timedelta(hours=3)
    index = {23: [(results, 'scores', {}), (cutoff + timedelta(minutes=1), 'late market', {}),
                  (prices, 'timely market', {})]}
    runs = []
    for stage, stamp in [('FP2', cutoff - timedelta(minutes=1)), ('FP3', cutoff + timedelta(minutes=1))]:
        folder = tmp_path/stage
        folder.mkdir()
        path = folder/'fantasy_constructor_summary.csv'
        path.touch()
        os.utime(path, (stamp.timestamp(), stamp.timestamp()))
        runs.append({'context': {'session': stage}, 'created_at': stamp.isoformat(), 'output_dir': str(folder)})
    monkeypatch.setattr(scorecard, '_lock', lambda *_: lock)
    monkeypatch.setattr(scorecard, 'held_plan', lambda *a, **k: None)

    def archive(_root, candidates, *, status, **_kwargs):
        entries = list(candidates)
        if status == 'unavailable':
            assert [entry[1] for entry in entries] == ['timely market']
            return market, {'captured_at': prices.isoformat()}
        assert [entry[1] for entry in entries] == ['scores']
        return market, {'captured_at': results.isoformat()}

    def forecasts(*_args, runs):
        assert [run['context']['session'] for run in runs] == ['FP2']
        pool = [{'code': row['code'], 'price': 10, 'points': int(row['actual_points'])} for row in market]
        return {'FP2': {'drivers': pool[:5], 'constructors': pool[5:]}}, {}

    def missing(*_args):
        raise ValueError('No earlier captures.')

    monkeypatch.setattr(scorecard, 'capture', archive)
    monkeypatch.setattr(scorecard, '_projections', forecasts)
    monkeypatch.setattr(scorecard, 'recent_form', missing)
    monkeypatch.setattr(scorecard, 'boxbox_at', lambda *_: (None, {'status': 'unavailable'}))
    row = scorecard._audit_weekend(tmp_path, tmp_path, tmp_path, index, runs, context, [],
                                   {'SessionStartDateISO8601': race_start.isoformat()}, results,
                                   scorecard.fantasy_scoring_for_season(2026)['team'])
    assert row['primary_stage'] == 'FP2' and row['late_stages'] == ['FP3']
    decision, = row['decisions']
    assert decision['mode'] == 'Fresh draft' and 'Keep' not in decision['scores']
    assert decision['scores'][scorecard.DRAFT]['points'] == 33
    assert scorecard._paired([row]) == []


def test_scorecard_retains_incomplete_sprint_and_writes_coverage(tmp_path, monkeypatch):
    lock = datetime(2026, 10, 10, 9, tzinfo=timezone.utc)
    race = lock + timedelta(days=1)
    path = scorecard.archive_root(tmp_path)/'schedules/2026.json'
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({'Data': {'Value': [
        {'Season': 2026, 'GamedayId': 17, 'MeetingName': 'Singapore Grand Prix',
         'SessionType': kind, 'SessionStartDateISO8601': stamp.isoformat()}
        for kind, stamp in [('Sprint Qualifying', lock), ('Race', race)]
    ]}}))
    monkeypatch.setattr(scorecard, 'forecast_feed', lambda *_: {'runs': []})
    report = scorecard.scorecard(tmp_path, tmp_path/'report', 2026, now=race + timedelta(days=1))
    sprint = report['coverage_summary'][1]
    assert sprint['weekends'] == 1 and sprint['scored_weekends'] == 0
    event, = report['weekends']
    assert event['format'] == 'Sprint' and event['decisions'] == []
    assert 'Singapore Grand Prix' in (tmp_path/'report/coverage.csv').read_text()
    assert '2026 Fantasy season scorecard' in (tmp_path/'report/report.html').read_text(encoding='utf-8')
    with pytest.raises(ValueError, match='unavailable for 2027'):
        scorecard.scorecard(tmp_path, tmp_path/'next', 2027)


def test_boost_comparison_keeps_same_driver_roster():
    result = scorecard._boost_check(
        {'assets': ['A', 'B', 'TEAM'], 'boost': 'A'},
        {'drivers': [{'code': code} for code in ('A', 'B', 'OUTSIDE')]},
        {'A': 12, 'B': 20, 'OUTSIDE': 50}, {'A': 10, 'B': 22, 'OUTSIDE': 30}, 2)
    assert result == {'workbench_driver': 'A', 'recent_form_driver': 'B',
                      'workbench_bonus': 10, 'recent_form_bonus': 22, 'boost_delta': -12}


def test_practice_pair_reoptimises_on_same_inputs_and_scores_each_choice():
    rules = {**scorecard.fantasy_scoring_for_season(2026)['team'], 'drivers': 1, 'constructors': 1}
    plan = {'current': [], 'bank': 0, 'free_transfers': 0, 'held_boost': '',
            'budget': 100, 'boost': True, 'include': [], 'exclude': []}
    projections = {stage: {'drivers': [{'code': 'A', 'price': 10, 'points': first},
                                       {'code': 'B', 'price': 10, 'points': second}],
                           'constructors': [{'code': 'TEAM', 'price': 10, 'points': 8}]}
                   for stage, first, second in [('FP2', 30, 10), ('FP3', 15, 35)]}
    actual = {'A': 32, 'B': 20, 'TEAM': 8}
    lineups, scores = scorecard._score_lineups(projections, 'FP3', plan, actual, rules, {})
    pair = scorecard._compare_practice_stages(projections, plan, actual, rules,
                                             lineups[scorecard.DRAFT], scores[scorecard.DRAFT])
    assert (pair['fp2']['points'], pair['fp3']['points'], pair['net_delta']) == (72, 48, -24)
    assert pair['asset_changed'] and pair['boost_changed']
    assert scorecard._compare_practice_stages({'FP3': projections['FP3']}, plan, actual, rules, {}, {}) is None


def test_season_evidence_chooses_newest_supported_report_across_workspaces(tmp_path):
    roots = [tmp_path/'local', tmp_path/'pc']
    for index, root in enumerate(roots):
        report = root/'outputs/fantasy_season_scorecard/20261201/report.json'
        report.parent.mkdir(parents=True)
        report.write_text(json.dumps({'schema_version': index + 1, 'year': 2026,
            'checked_at': f'2026-12-0{index + 1}T12:00:00Z', 'cutoff_minutes': 15,
            'weekends': [{'round': 23, 'event': 'Abu Dhabi Grand Prix', 'format': 'Standard',
                          'cutoff': None, 'market_status': 'missing', 'forecast_status': 'missing',
                          'results_status': 'available', 'eligible_stages': [], 'late_stages': [],
                          'issues': [], 'decisions': []}]}))
    newer_invalid = roots[1]/'outputs/fantasy_season_scorecard/20261202/report.json'
    newer_invalid.parent.mkdir()
    newer_invalid.write_text('invalid JSON')
    result = season_evidence(*roots)
    assert result['checked_at'] == '2026-12-02T12:00:00Z'
    assert result['weekends'][0]['event'] == 'Abu Dhabi Grand Prix'
