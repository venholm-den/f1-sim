from copy import deepcopy

import pytest

from scripts.phase5 import blend, local_weight, policies


def test_protocol():
    arms = policies()
    assert len(arms) == 20
    for control in ("local_yield", "ridge_rank"):
        assert arms[control] == (control, None, False)


def test_gate_shrinks_noisy_advantage_and_forgets_old_results():
    assert local_weight([]) == local_weight([1]) == 0
    assert local_weight([-999, 2, 2, 2, 2]) == .5
    assert 0 < local_weight([0, 4]) < .5


@pytest.mark.parametrize("gate", (False, True))
def test_blend_separates_markets(gate):
    form = dict(drivers=[dict(code="A", points=2)], constructors=[dict(code="X", points=2)])
    ridge = dict(drivers=[dict(code="A", points=6)], constructors=[dict(code="X", points=6)])
    original = deepcopy((form, ridge))
    assert blend(form, ridge, [], gate)["drivers"][0]["points"] == (2 if gate else 4)
    prediction = blend(form, ridge, [(form, ridge, {"A": 6, "X": 2})], gate)
    assert 4 < prediction["drivers"][0]["points"] < 6
    assert 2 <= prediction["constructors"][0]["points"] < 4
    assert (form, ridge) == original
