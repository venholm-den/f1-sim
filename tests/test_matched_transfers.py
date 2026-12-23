import pytest

from scripts.matched_transfers import attribution, consensus, evaluate, starts


def pick(driver, fee=0):
    return dict(drivers=[driver], constructors=['X'], boost=driver, penalty=fee)


def test_consensus_rejects_disagreement_and_charges_fees():
    picks = dict(keep=pick('A'), form=pick('B'), direct=pick('C', -10))
    prices = [dict(A=10, B=25, C=16, X=2), dict(A=10, B=9, C=40, X=2)]
    assert consensus(picks, prices) == 'direct'
    prices[0]['C'] = 15
    assert consensus(picks, prices) == 'keep'


def test_limitless_restores_held_boost():
    rows = [dict(year=2026, round=n, policy='control_3', chip=chip,
                 lineup=dict(boost=c), end=dict(current=['A']))
            for n, chip, c in [(1, None, 'A'), (2, 'limitless', 'B')]]
    assert starts(rows, 2026)[3][1] == 'A'
    with pytest.raises(ValueError):
        starts(rows[::-1], 2026)


def test_decompose_selection_and_multiplier():
    assert attribution(pick('B', -10), pick('A'), dict(A=10, B=17, X=2)) == dict(
        driver=7, constructor=0, boost=7, fee=-10)


def test_chip_timing_uses_common_engine_and_keeps_ordinary_scores_separate():
    def report(c):
        base = dict(pick(c), chip=None, triple=None, restores=False, next_free=2, next_bank=0.)
        return dict(baseline=base, alternatives=[dict(chip='no_negative', available=True,
                    lineup=dict(base, chip='no_negative'))], played=1, used=[], rounds_left=2)
    picks = dict(keep=pick('A'), form=pick('A'), direct=pick('B'), consensus=pick('B'))
    decision = picks, dict(form=report('A'), direct=report('B')), dict(form='no_negative'), 'direct'
    result = {c:dict(actual_points=2, protection=i) for i,c in enumerate('XAB')}
    rows = {r['policy']:r for r in evaluate(decision, result)}
    assert rows['form']['chip_gain'] == 2
    assert rows['form']['timing_only'] == 4
    assert rows['form']['vs_keep'] == 0
    assert rows['consensus']['timing_only'] == 0
