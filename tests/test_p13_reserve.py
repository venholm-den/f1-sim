from scripts.p13_boost import choose
from scripts.p13_reserve import keep


def test_protected_cash_stays_untouched_at_threshold():
    team = dict(constructors=["A","B"], transfers=1, transfers_in=["A"], transfers_out=["C"],
                expected_net=50, cost=20, budget=22, next_bank=2, penalty=0)
    state = dict(free_transfers=2)
    week = dict(constructors=[dict(code=c, price=p, points=v)
                              for c,p,v in [("A",10,14),("B",10,20),("C",11,10)]])
    assert keep(team, state, week, 1.01) is None
    fixed = keep(team, state, week, 1)
    assert fixed["next_bank"] == 1 and fixed["budget"] == 22
    assert fixed["cost"] == 21 and fixed["transfers"] == 0 and fixed["next_free"] == 3
    assert team["next_bank"] == 2


def test_keep_boost_only_on_ordinary_fallback_with_small_advantage():
    row = dict(chip=None, plan={"chips":[None]}, timing="missing",
               lineup=dict(boost="A", drivers=["A","B"]),
               projection=dict(drivers=[dict(code="A",points=18),dict(code="B",points=12)]))
    assert choose(row,"B",10) == "B"
    assert choose(row,"B",6) == "A"
    assert choose(row,"C",10) == "A"
    for modified in [dict(timing="timed"),dict(chip="limitless"),dict(plan={"chips":["final_fix"]})]:
        assert choose(dict(row,**modified),"B",10) == "A"
