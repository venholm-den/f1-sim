from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from scripts.retirement_decision_study import compare, grid_offsets, shrink


def test_prelock_shrink_preserves_field_and_uses_stage_estimate():
    data = pd.DataFrame(dict(grid_position=[1,2,3], grid_confidence=.5, reliability_score=[.1,.15,.2]))
    risk = shrink(data)
    np.testing.assert_allclose(risk.dnf_prob, [.125,.15,.175])
    adjusted = shrink(data, np.array([-.03,0,.03]))
    np.testing.assert_allclose(adjusted.dnf_prob, [.11,.15,.19])
    assert 'dnf_prob' not in data
    with pytest.raises(ValueError, match='complete estimated grid'):
        shrink(data.assign(grid_position=1),np.zeros(3))


def test_only_prior_non_duplicate_starts_fit_grid_bands():
    session = SimpleNamespace(results=pd.DataFrame(dict(GridPosition=[1,3,4,0],
        Status=['Finished','Finished','Retired','Retired'])))
    earlier = [(session,dict(year=2026,round=1))]
    context = dict(year=2026,round=2)
    np.testing.assert_allclose(grid_offsets(earlier,context),np.array([-1,-1,2])/153)
    for bad in [earlier*2,[(session,context)]]:
        with pytest.raises(ValueError,match='earlier'):
            grid_offsets(bad,context)


def test_boost_reversal_reconciles_projected_and_actual_points():
    before = pd.DataFrame(dict(pace=[10.,9.],penalty=[-1.,-1.]),index=['A','B'])
    after = before.assign(penalty=[-4.,-1.])
    pick = dict(assets=['A','B'],drivers=['A','B'],constructors=[],transfer_penalty=0,
                boost='A',actual_net_points=17.)
    changed = dict(pick,boost='B',actual_net_points=13.)
    delta = compare(pick,changed,before,after,{'A':7.,'B':3.})
    assert delta['old_margin']==-1 and delta['new_margin']==2
    assert delta['shift_penalty']==3 and delta['shift_pace']==0
    assert delta['actual_boost_delta']==delta['net_delta']==-4
    assert delta['actual_drivers_delta']==0
