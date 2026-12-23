import json

from src.app_services import fantasy_strategy as service


def test_direct_is_example_only_and_calendar_is_inventory_aware(tmp_path):
    for model in ('direct', 'baseline'):
        result = service.strategy(tmp_path, tmp_path, {}, ['wildcard'], 'example', model)
        assert result['model'] == model
        assert len(result['steps']) == 3
        calendar = result['calendar']
        assert [w['round'] for w in calendar] == list(range(18, 24))
        chips = [w['chip'] for w in calendar if w['chip']]
        assert len(chips) == len(set(chips)) and 'wildcard' not in chips
        for week in calendar:
            if week['chip'] == 'final_fix' or (week['round'] > 18 and week['chip'] in ('autopilot', 'no_negative')):
                assert week['gain'] is None
        if model == 'direct':
            assert {a['chip'] for a in result['chips'] if a['available']} == {'limitless', 'triple_boost'}
        json.dumps(result, allow_nan=False)
    assert not service.strategy(tmp_path, tmp_path, {}, [], 'current', 'direct')['ready']
    assert not service.strategy(tmp_path, tmp_path, {}, [], 'example', 'invalid')['ready']
    assert not list(tmp_path.iterdir())


def test_readiness_is_dated_and_incomplete():
    data = service.readiness()
    assert data['season'] == 2027 and data['checked_at']
    assert data['rounds'] == 24 and data['sprints'] == 10
    assert 'Archived' in data['message']
    assert any(not c['passed'] for c in data['checks'])
