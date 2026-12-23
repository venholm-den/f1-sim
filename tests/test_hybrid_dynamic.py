from copy import deepcopy

import pytest

from scripts import hybrid_dynamic as study


def sample():
    return [dict(year=2026, event='Example', round=1, timing='timed', policy=policy,
                 chip='wildcard', net=150., end={'bank':0.}) for policy in study.POLICIES]


def test_control_and_unmatched_policy():
    rows = sample()
    expected = deepcopy(rows[:1])
    assert study.validate(rows, expected).shape == (1,5)
    with pytest.raises(ValueError, match='Unmatched'):
        study.validate(rows[:-1], expected)
    rows[0]['end']['bank'] = .5
    with pytest.raises(ValueError, match='Control drift'):
        study.validate(rows, expected)


def test_chip_reuse():
    rows = sample() + [dict(r, round=2) for r in sample()]
    with pytest.raises(ValueError, match='repeated chip'):
        study.validate(rows, [r for r in rows if r['policy']=='dynamic'])


def test_untimed_uses_form_and_original_calendar(monkeypatch):
    base = dict(drivers=['A'])
    monkeypatch.setattr(study.d, 'view', lambda *a: dict(baseline=base))
    monkeypatch.setattr(study.d, 'calendar', lambda *a: dict(recommended=None))
    for policy in study.POLICIES:
        _, decision = study.choose(policy, {}, None, [], [], {1:{}}, 1, {}, None, None, {})
        assert decision['lineup'] == base and decision['source'] == 'form'


def test_recenter_draws_and_protection(monkeypatch):
    def inspect(week, **kwargs):
        return kwargs
    monkeypatch.setattr(study.u, 'chip_strategy', inspect)
    week = dict(drivers=[dict(code='A', points=15)], constructors=[])
    ref = (dict(drivers=[dict(code='A', points=10)]), {'A':[8,12]}, {})
    report = study.hybrid_report(week, dict(current=[]), [{'A':{'protection':4}}], {}, ref)
    assert report['draws'] == {'A':[13,17]}
    assert report['clipped'] == {'A':17}
