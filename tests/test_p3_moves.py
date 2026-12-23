from copy import deepcopy

import pytest

from scripts import p3_moves as moves
from src.fantasy_chip_strategy import State, _lineup


def inputs():
    ds = [dict(code=c, price=10, points=p) for c, p in zip("ABCDEFGH", [25, 16, 14, 9, 8, 12, 10, 9.9])]
    cs = [dict(code=c, price=p, points=v) for c, p, v in [("X", 10, 12), ("Y", 10, 14), ("Z", 10.5, 30)]]
    quote = [dict(code=a["code"], asset_id=a["code"], asset_type=kind,
                  season=2026, round=3, price=a["price"])
             for kind, rows in [("driver", ds), ("constructor", cs)] for a in rows]
    state = dict(current=list("ABCDEXY"), bank=0, played=2, free_transfers=2, rounds_left=9)
    original = _lineup(ds, cs, State(tuple(state["current"]), played=2), 2, None, None, None)
    return dict(drivers=ds, constructors=cs), state, original, quote, [], False


def test_carry_sacrifices_one_point_for_transfer_without_mutation():
    args = inputs()
    before = deepcopy(args)
    team = moves.choose("move3_carry", *args)
    assert team["transfers_in"] == ["F"] and team["transfers_out"] == ["E"]
    assert team["next_free"] == 3 and team["next_bank"] == 0 and team["penalty"] == 0
    assert team["expected_net"] == args[2]["expected_net"] - 1
    assert args == before


def test_budget_recourse_switches_only_when_future_upgrade_affordable(monkeypatch):
    args = inputs()
    original = args[2]
    assert original["transfers_in"] == ["F", "G"]
    assert moves.choose("move3_recourse", *args) is original
    monkeypatch.setattr(moves, "projected_prices",
                        lambda q, h, n: {a["code"]: 10.6 if a["code"] == "H" else a["price"] for a in q})
    team = moves.choose("move3_recourse", *args)
    assert team["transfers_in"] == ["F", "H"] and team["next_free"] == 2
    assert team["boost"] == "A" and team["cost"] == 70 and team["next_bank"] == 0
    assert team["expected_net"] == pytest.approx(original["expected_net"] - 0.1)


def test_recourse_rejects_overlapping_history():
    args = inputs()
    args[4].append({"A": args[3][0]})
    with pytest.raises(ValueError, match="History"):
        moves.choose("move3_recourse", *args)


@pytest.mark.parametrize("policy", moves.POLICIES)
def test_preserves_final_round_chips_and_inactive_holdings(policy):
    week, state, original, quote, prior, sprint = inputs()
    for new_state, new_team in [(dict(state, rounds_left=1), original),
                                (state, dict(original, chip="wildcard")),
                                (dict(state, current=list("ABCDIXY")), original)]:
        assert moves.choose(policy, week, new_state, new_team, quote, prior, sprint) is new_team
