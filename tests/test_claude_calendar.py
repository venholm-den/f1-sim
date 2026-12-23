import pytest

from scripts import claude_calendar as study


def test_preserve_unknown_slots_and_post_qualifying_reserve():
    original = {'wildcard': 20, 'final_fix': 12, 'triple_boost': 30}
    changed = study.adjust(original, 2, True, study.SETTINGS['claude_mild'])
    assert changed == pytest.approx({'wildcard': 20 * .98**2, 'final_fix': 12,
                                     'triple_boost': 30 * .99**2 * 1.05})
    assert original['wildcard'] == 20


def test_no_sprint_premium_and_floor():
    row = study.adjust({'autopilot': 0, 'no_negative': 10}, 4, False,
                       study.SETTINGS['claude_balanced'])
    assert row == pytest.approx({'autopilot': 0, 'no_negative': 10 * .97**4 - 1})


def test_endgame_reverts_to_original_plan(monkeypatch):
    original = {'gains': [{'wildcard': 10}, {'limitless': 15}]}
    monkeypatch.setattr(study.engine.d, 'calendar', lambda *args: original)
    result = study.calendar(study.SETTINGS['claude_aggressive'], {}, [], [], {}, 22,
                            {'rounds_left': 2, 'used': []}, {})
    assert result is original


def test_combined_hurdle_only_when_available():
    assert study.buffer('claude_mild_buffer', None, 2) is None
    assert study.buffer('claude_mild_buffer', 0, 2) == 5
    assert study.buffer('claude_mild', 12, 2) == 12
