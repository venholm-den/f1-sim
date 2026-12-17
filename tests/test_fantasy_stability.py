import hashlib
import json

import numpy as np
import pytest

from src.fantasy_stability import seed_stability, batch_stability

RULES = dict(drivers=1, constructors=1)


def pool(a=10, b=12, c=9):
    return dict(drivers=[dict(code=code, team='X', price=5., points=value)
                         for code,value in zip('ABC',(a,b,c))],
                constructors=[dict(code='TEAM',team='X',price=6.,points=4)])


def test_seed_means_can_outvote_majority_and_respect_exclusions():
    seeds = {42:pool(), 123:pool(), 777:pool(20)}
    result = seed_stability(seeds, {}, rules=RULES)
    assert result['pooled']['assets'] == ['A','TEAM']
    assert result['agreement']==1 and result['review']
    assert result['min_gain'] is None and result['boost_agreement']==1
    assert seed_stability(seeds, dict(exclude=['A']),rules=RULES)['stable']
    json.dumps(result, allow_nan=False)


def test_held_fee_and_boost_evaluated_across_every_seed():
    plan = dict(current=['A','TEAM'],held_boost='A',free_transfers=0)
    result = seed_stability({42:pool(b=14), 777:pool(b=18)},plan,rules=RULES)
    assert result['pooled']['transfer_penalty']==-10
    assert result['pooled']['boost']=='B'
    assert result['min_gain']==-2 and result['max_gain']==6 and result['review']
    with pytest.raises(ValueError):
        seed_stability({42:pool(), 777:pool()},dict(current=plan['current']),rules=RULES)


def test_boost_only_disagreement_flagged_even_with_same_roster():
    plan = dict(current=['A','B','TEAM'],held_boost='A',include=['A','B'])
    report = seed_stability({42:pool(),777:pool(13)},plan,rules=dict(drivers=2, constructors=1))
    assert report['roster_agreement']==2 and report['boost_agreement']==1
    assert report['review'] and report['min_gain']==-1 and report['max_gain']==2


def test_cross_market_or_bad_projection_fails():
    changed=pool()
    changed['drivers'][0]['price']=6
    for invalid in ({42:pool()}, {42:pool(),777:changed}, {42:pool(),777:pool(np.nan)}):
        with pytest.raises(ValueError):
            seed_stability(invalid,{},rules=RULES)


def test_verified_batch_diagnostics_apply_complete_draw_means(tmp_path):
    path = tmp_path/'draws.npz'
    np.savez(path,drivers=list('ABC'),constructors=['X'],
             driver_points=np.array([[13.,13,13,6,5],[12.,12,12,12,12],[9.,9,9,9,9]]),
             constructor_points=np.full((1,5),4.))
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    def run(checksum=sha,forecast=None,n=5):
        return batch_stability(path,checksum,forecast or pool(),{},n_sims=n,batches=2,rules=RULES)
    result = run()
    assert result['method']=='split_batches' and result['sample_size']==5
    assert result['agreement']==1 and result['review'] and result['pooled']['boost']=='B'
    assert run('bad') is None and run(n=6) is None and run(forecast=pool(11)) is None
    partial=pool()
    partial['drivers'].pop()
    assert run(forecast=partial) is None
