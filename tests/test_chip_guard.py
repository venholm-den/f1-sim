import pytest

from scripts.chip_guard import boosted, guarded, score


def team(driver, fee=0):
    return dict(drivers=[driver], constructors=['Z'], boost=driver, penalty=fee)


def test_guard_strict_and_after_fees():
    keep, proposal = team('A'), team('B',-10)
    form = dict(A=10,B=20,Z=3)
    direct = dict(A=10,B=30,Z=3)
    assert guarded('agree',proposal,keep,form,direct) == (proposal,10)
    assert guarded('buffer',proposal,keep,form,direct) == (keep,10)
    assert guarded('agree',proposal,keep,dict(form,B=15),direct) == (keep,0)
    assert guarded('buffer',proposal,keep,dict(form,B=21),direct) == (proposal,12)


def test_boost_changes_only_multiplier_and_expected_score():
    lineup = dict(team('A'),drivers=['A','B'],next_bank=3, next_free=2)
    values = dict(A=5,B=10,Z=7)
    assert score(lineup,values) == 27
    assert boosted(lineup,values) == dict(lineup,boost='B',expected_net=32)
    assert lineup['boost']=='A'


def test_unknown_guard_rejected():
    with pytest.raises(ValueError,match='Unknown'):
        guarded('invalid',None,None,None,None)
