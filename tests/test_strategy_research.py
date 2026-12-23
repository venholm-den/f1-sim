import json

import pytest

from src.app_services import fantasy_strategy as service


def test_blend_pairs_all_assets_and_rejects_drift():
    direct = json.loads(service.EXAMPLE.with_name('strategy_models.json').read_text(encoding='utf8'))['direct']
    hybrid, pairs = service._experimental_week(direct, 'hybrid')
    assert len(pairs) == 33
    for asset in hybrid['drivers'] + hybrid['constructors']:
        assert asset['points'] == pytest.approx(sum(pairs[asset['code']]) / 2)
    direct['drivers'][0]['price'] += .1
    with pytest.raises(ValueError, match='inputs changed'):
        service._experimental_week(direct, 'form')


def test_comparison_is_read_only_and_uses_real_alternatives(tmp_path):
    estimates = {}
    for model in ('direct', 'form', 'hybrid'):
        r = service.strategy(tmp_path, tmp_path, {}, [], 'example', model)
        assert r['model'] == model and 'vs Keep' in r['confidence']
        assert len(r['calendar']) == 6
        assert all(not c['available'] for c in r['chips'] if c['chip'] in ('autopilot','no_negative'))
        estimates[model] = r['alternatives'][0]['points']
        assert not service.strategy(tmp_path, tmp_path, {}, [], 'current', model)['ready']
    assert estimates['hybrid'] == pytest.approx((estimates['direct']+estimates['form'])/2, abs=.011)
    assert len(set(estimates.values())) == 3
    report = service.research()
    assert len(report['sections']) >= 4
    assert all(row['detail'] for section in report['sections'] for row in section['rows'])
    assert not list(tmp_path.iterdir())


def test_agreement_includes_fees_and_held_multiplier():
    points = {'A': (2, 4), 'B': (8, 8)}
    plan = dict(current=['A'], held_boost='A')
    step = dict(assets=['B'], boost='B', transfer_penalty=-10)
    message = service._agreement(points, plan, step)
    assert '1/2' in message and '+2.0' in message and '-2.0' in message
