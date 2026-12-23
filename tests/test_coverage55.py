from datetime import datetime

import pytest

from scripts.coverage55 import eligible


def test_frozen_entry():
    assert eligible(*sample())


def sample():
    event = dict(roundNumber=1, name='Test', sprint=False)
    context = dict(year=2026, event='Test', round=1, session='FP3',
                   data_cutoff_utc='2026-03-01T08:00:00Z')
    return dict(category='prospective', context=context,
                created_at_utc='2026-03-01T09:00:00Z'), event, datetime.fromisoformat('2026-03-01T10:00:00Z')


@pytest.mark.parametrize('change', [dict(event='Other'),dict(session='Q'),dict(round=2),
                                    dict(data_cutoff_utc='2026-03-01T09:05:00Z')])
def test_invalid_context(change):
    m, e, lock = sample()
    m['context'].update(change)
    assert not eligible(m,e,lock)


def test_sprint_late_or_reconstructed():
    m,e,lock = sample()
    assert not eligible(m,dict(e,sprint=True),lock)
    assert not eligible(dict(m,category='historical'),e,lock)
    assert not eligible(dict(m,created_at_utc=lock.isoformat()),e,lock)
