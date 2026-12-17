from copy import deepcopy

from scripts.fantasy_scenarios import compare_prices


def test_price_sensitivity_rescores_the_same_move_and_replans_the_response():
    def week(rnd, scores, prices):
        drivers = [dict(code=c, points=p, price=v) for c, p, v in zip('ABC', scores, prices)]
        return dict(event=str(rnd), round=rnd, drivers=drivers, constructors=[dict(code='X', points=2, price=4)])

    weeks = [week(1, [3, 4, 0], [5, 5, 7]), week(2, [1, 1, 20], [7, 5, 7])]
    original = deepcopy(weeks)
    rules = dict(drivers=1, constructors=1, free_transfers=1, transfer_penalty=-10, boost_multiplier=2)
    result = compare_prices(weeks, ['A', 'X'], 0, 1, rules=rules)
    assert result['price_sensitive']
    assert weeks == original
    assert result['plans']['flat']['move']['boost'] == 'B'
    hold = result['plans']['forecast']
    assert hold['move']['boost'] == 'A'
    assert hold['scenarios']['flat']['gain_vs_one_week'] == -2
    assert hold['scenarios']['forecast']['gain_vs_one_week'] == 36
    assert hold['scenarios']['forecast']['next_move']['boost'] == 'C'
    assert hold['scenarios']['flat']['next_move']['boost'] != 'C'
