import pytest

from scripts.fix_challenge import POLICIES, threshold


@pytest.mark.parametrize("name", POLICIES)
def test_cannot_unlock_ineligible_fix(name):
    assert threshold(name, None, 5) is None


def test_decline_and_buffers():
    assert threshold("fix_pass", 0, 1) is None
    assert threshold("fix_control", 12, 4) == 12
    assert threshold("fix_half", 12, 4) == 6
    assert threshold("fix_buffer", 12, 4) == 17
    assert threshold("fix_cautious", 12, 4) == 22


def test_decay_only_in_last_six_rounds():
    assert [threshold("fix_decay", 12, n) for n in range(1, 9)] == [0, 2, 4, 6, 8, 10, 12, 12]
