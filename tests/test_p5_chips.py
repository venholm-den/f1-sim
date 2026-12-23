from copy import deepcopy

import pytest

from scripts import p5_chips as chips


def fixture():
    week = dict(drivers=[dict(code=c, price=10, points=10) for c in "ABCDEFGH"],
                constructors=[dict(code=c, price=10, points=10) for c in "XYZ"])
    lineup = dict(drivers=list("ABCDE"), constructors=list("XY"), restores=False,
                  next_bank=0, next_free=2)
    limitless = dict(lineup, restores=True, next_bank=30)
    report = dict(current=list("FGHDEYZ"), baseline=lineup, played=2, used=[], rounds_left=3,
                  alternatives=[dict(chip="limitless", available=True, lineup=limitless)])
    base = dict(gains=[dict(limitless=15, final_fix=12), dict(limitless=20, final_fix=12),
                       dict(limitless=8, final_fix=12)])
    return report, base, week


def test_limitless_restores_original_holdings_and_cash(monkeypatch):
    report, base, week = fixture()
    before = deepcopy((report, base, week))
    calls = []

    def optimise(ds, cs, state, free, *args):
        calls.append((state.assets, state.bank, free))
        return dict(expected_net=100 + state.bank)

    monkeypatch.setattr(chips, "_lineup", optimise)
    result = chips.adjust("chip_recourse", report, base, week, [], False)
    assert calls == [(tuple("ABCDEXY"), 0, 2), (tuple("DEFGHYZ"), 30, 2)]
    assert result["gains"][0]["limitless"] == 30
    assert result["recommended"] == "limitless"
    assert (report, base, week) == before


def test_future_uncertainty_changes_joint_assignment():
    report, base, week = fixture()
    base["gains"][0]["limitless"] = 18
    a, b = [chips.adjust(name, report, base, week, [], False) for name in chips.POLICIES]
    assert a["recommended"] is None
    assert b["recommended"] == "limitless"
    assert b["gains"][1:] == [dict(limitless=17, final_fix=12), dict(limitless=11, final_fix=12)]
    assert b["chips"].count("limitless") == 1


@pytest.mark.parametrize("policy", chips.POLICIES)
def test_terminal_and_spent_chips(policy):
    report, base, week = fixture()
    report.update(rounds_left=1, used=["limitless"])
    base["gains"] = [base["gains"][0]]
    result = chips.adjust(policy, report, base, week, [], False)
    assert result["recommended"] is None
    assert result["gains"] == base["gains"]
    assert result["post_q_hurdle"] == 0

