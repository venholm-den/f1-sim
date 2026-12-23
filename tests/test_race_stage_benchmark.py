import pandas as pd
import pytest

from scripts.race_stage_benchmark import baseline, evaluate, matches, paired, verify


def race(rnd=1, session='PRE', trial=False):
    return pd.DataFrame(dict(year=2026, round=rnd, session=session, Driver=list('ABCD'),
                             actual_position=[1,2,3,4], actual_dnf=[0.,0.,1.,float('nan')],
                             avg_finish=[1.,2.,3.,4.], podium_chance=[1.,1.,1.,0.], dnf_chance=[0.,0.,1.,1.],
                             arm='simulation' if trial else 'established',
                             split='prospective_capture' if trial else 'development'))


def test_score_excludes_unknown_retirements_and_ranks_predictions():
    frame = race().set_index('Driver')
    frame['avg_finish'] = [1.5, 2.5, 3.5, 4.]
    score = evaluate(frame)
    assert score['order_mae'] == score['dnf_brier'] == score['podium_brier'] == 0.
    assert score['known'] == 3 and score['finish_mae'] == .375


def test_history_ignores_current_outcomes():
    target = race().set_index('Driver')
    form = baseline(target, [])
    assert form.avg_finish.eq(2.5).all() and form.podium_chance.eq(.75).all()


def test_trial_comparators_never_train_on_prior_trial_scores():
    first = race(1, trial=True)
    first['actual_position'] = [4,3,2,1]
    scores = matches(pd.concat([first, race(2, trial=True)]))
    assert scores[scores.arm.eq('prior_form')].order_mae.tolist() == [1., 1.]
    assert all(row['low'] is None for row in paired(scores))


def test_cross_stage_outcome_drift_rejected():
    q = race(session='Q')
    q['actual_position'] = [4,3,2,1]
    with pytest.raises(ValueError, match='Mismatched'):
        matches(pd.concat([race(), q]))


def test_incomplete_pair_rejected():
    scored = matches(pd.concat([race(), race(2)]))
    with pytest.raises(ValueError, match='Unmatched'):
        list(paired(scored.iloc[:-1]))


def test_changed_input_rejected(tmp_path):
    file = tmp_path / 'data'
    file.write_bytes(b'changed')
    with pytest.raises(ValueError, match='Changed'):
        verify(file, 'wrong')
