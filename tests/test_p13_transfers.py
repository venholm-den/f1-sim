import pytest

from scripts.p13_transfers import hold, verify_prefix


def test_hold_no_spend_and_no_unavailable_boost():
    state = dict(current=list("ABCDEFG"), bank=1.2, free_transfers=2)
    quote = [dict(code=c, price=10, asset_type="driver" if c <= "E" else "constructor")
             for c in state["current"]]
    chosen = dict(chip=None, transfers=3, boost="X", penalty=-10)
    team = hold(state, "A", quote, chosen)
    assert team["drivers"] + team["constructors"] == state["current"]
    assert team["cost"] == 70 and team["boost"] == "A"
    assert team["next_free"] == 3 and team["next_bank"] == 1.2
    assert team["transfers"] == team["penalty"] == 0
    assert hold(state, "A", quote, dict(chosen, boost="B"))["boost"] == "B"
    with pytest.raises(ValueError, match="inactive"):
        hold(state, "A", quote[:-1], chosen)


def test_prefix_and_origin_must_match():
    first = dict(policy="recent", net=100)
    start = dict(start={"bank": 2}, held_boost="A")
    alternative = [dict(first, policy="hold"), dict(start, lineup={"transfers":0}, chip=None)]
    verify_prefix([first, start], alternative, 2)
    with pytest.raises(ValueError, match="Prefix drift"):
        verify_prefix([dict(first, net=99), start], alternative, 2)
    with pytest.raises(ValueError, match="Invalid hold"):
        verify_prefix([first, dict(start, start={"bank":3})], alternative, 2)
