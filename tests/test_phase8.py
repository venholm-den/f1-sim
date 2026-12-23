from scripts.phase8 import budget_prices, settle_cash, rank_choice, PACE, VALUE


def test_sale_keeps_actual_and_planning_bank_separate():
    prices = {"A": 14.5}
    prior = [{"A": {"price_change": .6}}]
    conservative, difference = budget_prices("reserve", prices, {"A":13.9}, {"A"}, prior)
    assert (conservative, difference) == ({"A":13.9}, .6)
    team = dict(budget=100., next_bank=.2, restores=False)
    assert settle_cash(team, "reserve", .6, difference) == 1.2
    assert team["next_bank"] == 1.4 and team["budget"] == 101.2
    assert prices == {"A":14.5}
    assert budget_prices("reserve", {"A":12}, {"A":13.9}, {"A"}, prior) == ({"A":12}, 0.)


def test_limitless_does_not_realize_sale():
    team = dict(budget=100., next_bank=.2, restores=True)
    assert settle_cash(team, "reserve", .6, .6) == .6
    assert team["next_bank"] == .8 and team["budget"] == 101.2


def test_adverse_cap_releases_cash_after_sale():
    cap, diff = budget_prices("adverse", {"A":14.5}, {"A":13.9}, {"A"}, [{"A":{"price_change":.6}}])
    assert (cap, diff) == ({"A":13.3}, 1.2)
    team = dict(budget=100., next_bank=.2, restores=False)
    assert settle_cash(team, "adverse", 0, diff) == 0
    assert team["next_bank"] == 1.4


def test_rank_choice_uses_realised_top_picks():
    def week(order):
        return dict(drivers=[], constructors=[dict(code=c,points=i) for i,c in enumerate(order)])
    assert rank_choice([]) == PACE
    assert rank_choice([(2024,2,week("ABC"),week("CBA"),dict(A=5,B=0,C=1))]) == VALUE
