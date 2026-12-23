from scripts.fantasy_season_strategy import phase, rescore_boost, settle


def market():
    return dict(points={'a': 10, 'b': 20, 'c': 5, 'd': 1, 'e': 2, 'x': 30, 'y': 3},
                actual={'a': 4, 'b': -6, 'c': 9, 'd': 1, 'e': 0, 'x': 12, 'y': -2},
                nn_actual={'a': 4, 'b': 3, 'c': 9, 'd': 1, 'e': 0, 'x': 12, 'y': 0})


def decision():
    return dict(drivers=['a', 'b', 'c', 'd', 'e'], constructors=['x', 'y'], penalty=-10, boost='a')


def test_boost_follows_points_not_price_term():
    m = market()
    assert rescore_boost(m, decision(), None)['boost'] == 'b'
    tb = rescore_boost(m, decision(), 'triple_boost')
    assert (tb['triple'], tb['boost']) == ('b', 'a')


def test_settlement_by_chip():
    m = market()
    d = rescore_boost(m, decision(), None)
    base = 4 - 6 + 9 + 1 + 0 + 12 - 2 - 10
    assert settle(m, d) == base - 6
    assert settle(m, d, 'autopilot') == base + 9
    tb = rescore_boost(m, decision(), 'triple_boost')
    assert settle(m, tb, 'triple_boost') == base + 2 * -6 + 4
    assert settle(m, d, 'no_negative') == 4 + 3 + 9 + 1 + 0 + 12 + 0 - 10 + 3


def test_phase_thirds():
    assert [phase(i, 24) for i in (0, 7, 8, 15, 16, 23)] == ['early', 'early', 'mid', 'mid', 'late', 'late']
