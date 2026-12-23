import numpy as np
import pandas as pd
import pytest

from src.race_ensemble import predict, slot_podium


def field(n=22):
    drivers = [f'R{i}' for i in range(n)]
    return pd.DataFrame(dict(avg_finish=np.arange(1,n+1), podium_chance=3/n, dnf_chance=.08), index=drivers)


def test_pre_uses_prior_form_and_rejects_later_information():
    s = field()
    grid = 23 - s.avg_finish
    result = predict('PRE', s, form=s, estimated_grid=grid)
    assert result.avg_finish.eq(11.5).all()
    assert result.index.name == 'Driver'
    for key in ('qualifying', 'podium_grid'):
        with pytest.raises(ValueError):
            predict('PRE', s, form=s, estimated_grid=grid, **{key:grid})


def test_fp2_separates_practice_order_from_podium_and_risk():
    s = field()
    grid = 23 - s.avg_finish
    result = predict('FP2', s, form=s, estimated_grid=grid, podium_grid=s.avg_finish,
                     retirement=(s.avg_finish/50).iloc[::-1])
    assert result.avg_finish.eq(11.5).all()
    assert result.podium_chance.idxmax() == 'R0'
    assert result.dnf_chance.iloc[0] == .02
    assert result.podium_chance.sum() == pytest.approx(3)


@pytest.mark.parametrize('n', [19,20,22])
def test_q_preserves_mass_and_falls_back_without_all_cause(n):
    sim = field(n)
    q = n+1-sim.avg_finish
    result = predict('Q', sim, qualifying=q)
    assert result.avg_finish.eq((n+1)/2).all()
    assert result.podium_chance.sum() == pytest.approx(3)
    assert result.dnf_chance.iloc[0] == pytest.approx(.25*.08 + .75*.12768798109355384)
    assert slot_podium(q).iloc[-1] == pytest.approx(60/77)


def test_bad_risk_grid_and_roster_rejected():
    sim = field()
    with pytest.raises(ValueError):
        predict('Q', sim, qualifying=sim.avg_finish, retirement=sim.avg_finish)
    with pytest.raises(ValueError):
        predict('Q', sim, qualifying=sim.avg_finish.iloc[1:])
    with pytest.raises(ValueError):
        predict('Q', sim, qualifying=sim.avg_finish.clip(2))
    with pytest.raises(ValueError):
        predict('PRE', sim.assign(dnf_chance=np.nan), form=sim, estimated_grid=sim.avg_finish)
