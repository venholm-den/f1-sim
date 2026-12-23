import pytest

from scripts.p10_accuracy import predict, settle


def test_past_only_and_pooling():
    field = [dict(code="A", team="X", asset_type="driver", price=10),
             dict(code="B", team="X", asset_type="driver", price=5),
             dict(code="X", team="X", asset_type="constructor", price=15)]
    prior = [((2025,24), [dict(code="A",team="X",finish=1,qualifying=1,dnf=0),
                          dict(code="B",team="X",qualifying=2,dnf=1),
                          dict(code="X",team="X",constructor=20)])]
    result = predict(field, prior, (2026,1), True)
    assert result["constructor"]["X"] == pytest.approx((25, 50/3*1.25))
    assert result["dnf"]["B"][0] == 1
    assert .5 < result["dnf"]["B"][1] < 1
    for stamp in [(2025,24),(2025,23)]:
        with pytest.raises(ValueError,match="chronological"):
            predict(field, prior, stamp, False)
    with pytest.raises(ValueError,match="chronological"):
        predict(field, prior * 2, (2026,1), False)


def test_unknown_classifications_stay_unknown():
    field = [dict(code="A",team="X",asset_type="driver",asset_id="X_A")]
    driver = dict(qualifyingPosition="NT",racePosition="DQ",raceDnf=True)
    assert settle({"X_A":driver},field,{"A":float("nan")}) == [dict(code="A",team="X")]
