from collections import defaultdict

import numpy as np
import pytest

from scripts.direct_fantasy import forecast
from src.direct_fantasy import features, predict, targets


def test_driver_and_constructor_components_reconcile():
    asset = {'raceResult': {
        'Q':{'totalPoints':{'points':8},'teamworkPoints':{'points':5}},
        'S':{'totalPoints':{'points':6},'positionsGained':{'points':-2},'overtakes':{'points':3}},
        'R':{'totalPoints':{'points':15},'positionsGained':{'points':4},'overtakes':{'points':2},
             'fastestPitStopPoints':{'points':4}}}}
    np.testing.assert_allclose(targets(asset,29),[5,2,9,13])
    with pytest.raises(ValueError):
        targets(asset,30)


def origin():
    a = dict(code='A', price=12, points=15)
    pool = dict(drivers=[a], constructors=[])
    return dict(year=2026, round=1, event='Test', format='Standard', control=pool, combined=pool)


def test_origin_outcomes_never_in_features():
    o = origin()
    training = defaultdict(list)
    empty, x, _ = forecast(o, training, [])
    o['control']['drivers'][0]['actual_points'] = 200
    same, x2, _ = forecast(o, training, [])
    assert empty == same == {'drivers':[dict(code='A',price=12,points=15)], 'constructors':[]}
    np.testing.assert_array_equal(x['drivers','A'], x2['drivers','A'])
    with pytest.raises(ValueError):
        forecast(o,training,[((2026,1),'Test',{})])


def test_future_supervision_rejected_and_shrinkage():
    x = np.ones(3)
    train = [((2025,5),x,np.array([2.,-1.,1.,6.]))]
    value, parts = predict((2025,6),x,train,10)
    assert value == pytest.approx((parts.sum()+80)/9)
    with pytest.raises(ValueError):
        predict((2025,5),x,train,10)


def test_earlier_history_changes_categories():
    o = origin()
    x = features(o,'drivers',o['control']['drivers'][0],15,
                 [((2025,5),'Test',{'drivers':{'A':[5,-3,0,15]}})])
    np.testing.assert_allclose(x[-5:],[1,-1,0,1,1])

