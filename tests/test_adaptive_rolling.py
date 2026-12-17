import pytest

from scripts.adaptive_rolling import POLICIES, select_arms


def test_fallback_cannot_select_a_target_forecast():
    for item in (None, {'timing':'stage_only'}):
        assert select_arms(item, {}) == {p:'form' for p in POLICIES}


def test_requires_unique_matched_control_and_challenger():
    item = dict(year=2026, round=4, event='Sample', stage='FP1', format='Sprint', timing='timed')
    key = (2026, 4, 'Sample', 'FP1', 'Sprint')
    choices = {key:dict(control='control', combined='combined', adaptive='control', format_only='combined')}
    assert select_arms(item, choices)['adaptive'] == 'control'
    with pytest.raises(KeyError):
        select_arms(dict(item, stage='SQ'), choices)
    choices[key]['control'] = 'combined'
    with pytest.raises(ValueError):
        select_arms(item, choices)
