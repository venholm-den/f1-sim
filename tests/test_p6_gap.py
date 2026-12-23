from scripts.p6_gap import diagnose, swaps


def test_swap_undoes_fee_and_keeps_named_boost():
    team = dict(drivers=["A", "B"], constructors=[], boost="A", triple=None,
                cost=20, budget=20, penalty=-10, chip=None)
    market = {"drivers": {x: dict(price=p) for x, p in zip("ABCDE", [10, 10, 10, 11, 10])}}
    state = dict(current=["A", "C"], free_transfers=0)
    pts = dict(A=-50, B=5, C=6, D=100, E=3)
    assert list(swaps(team, state, market, pts)) == [(11, "B to C", 0), (-2, "B to E", 10)]
    team.update(chip="limitless", penalty=0)
    assert (95, "B to D", 0) in swaps(team, state, market, pts)


def test_diagnose_multipliers():
    team = dict(drivers=["A", "B", "C"], constructors=[], boost="A", triple="B",
                chip="triple_boost", cost=30, budget=30, penalty=0)
    row = dict(start={"current": []}, lineup=team, chip=team["chip"], event="GP", timing="missing",
               net=24, round=1, fix=None)
    event = dict(constructors=[], drivers=[
        dict(abbreviation=c, price=10, isActive=True, raceResult={"R": dict(
            totalPoints=dict(points=v, nnPoints=max(v, 0)))}) for c, v in zip("ABC", [1, 4, 10])])
    result = diagnose(row, event)
    assert result["captain_gain"] == 15
    assert result["best_double_triple"] == "B / C"
    assert result["chip_effect"] == 8
    team.update(chip="autopilot", triple=None)
    row.update(chip="autopilot", net=25)
    auto = diagnose(row, event)
    assert auto["captain_gain"] == 0
    assert auto["chip_effect"] == 9
