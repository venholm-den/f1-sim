from scripts.portfolio55 import objective, choose_team


def test_projected_growth_counted_once_even_on_boost():
    team = dict(drivers=['A'], constructors=['C'], boost='A', penalty=-10, next_free=3)
    assert objective(team, {'A': 10, 'C': 20}, {'A': 1., 'C': 0.}, 3., 2.) == 35


def test_reserved_transfer_recosted_against_true_allowance():
    week = dict(drivers=[dict(code=c, price=10., points=p) for c,p in
                         zip('ABCDEFG', [20.,15.,14.,7.,6.,11.,9.])],
                constructors=[dict(code=c, price=15., points=30.) for c in 'XY'])
    state = dict(current=list('ABCDEXY'), bank=0., free_transfers=2, used=[], played=1)
    original = dict(drivers=list('ABCFG'), constructors=list('XY'), boost='A',
                    penalty=0, next_free=2)
    gains = dict.fromkeys('ABCDEFGXY', 0.)
    selected = choose_team(week, state, original, gains, 0., 3.)
    assert selected['transfers_in'] == ['F']
    assert selected['next_free'] == 3
    assert selected['penalty'] == 0
    assert choose_team(week, state, original, gains, 0., 1.) == original
