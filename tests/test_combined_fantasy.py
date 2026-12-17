from itertools import product

import pandas as pd
import pytest

from scripts.combined_fantasy_review import ARMS, DRAFT, KEEP, POLICIES, SEEDS, pair


def sample():
    return pd.DataFrame([
        dict(year=2025, round=2, event='A', timing='timed', format='Standard', stage='FP3',
             seed=s, arm=a, policy=p, assets='ABC', boost='A', net=5, vs_keep=0)
        for s,a,p in product(SEEDS, ARMS, POLICIES)
    ])


def test_pair_averages_seeds_before_weekends():
    rows = sample()
    changed = rows.arm.eq('combined') & rows.seed.eq(42) & rows.policy.eq(DRAFT)
    rows.loc[changed, ['boost','net']] = ['C', 11]
    out = pair(rows)
    assert len(out) == len(ARMS)*len(POLICIES)
    row = out[out.arm.eq('combined') & out.policy.eq(DRAFT)].iloc[0]
    assert row.delta == 2 and row.changed == pytest.approx(1/3)


def test_incomplete_comparison_rejected():
    rows = sample()
    for bad in (rows.iloc[1:], rows[rows.seed!=42], pd.concat([rows, rows.iloc[:1]])):
        with pytest.raises(ValueError, match='Incomplete'):
            pair(bad)


def test_keep_and_identical_actions_are_invariant():
    rows = sample()
    rows.loc[rows.policy.eq(KEEP) & rows.arm.eq('combined'), 'boost'] = 'B'
    with pytest.raises(ValueError, match='changed held'):
        pair(rows)
    rows = sample()
    rows.loc[rows.arm.eq('retirement'), 'net'] = 8
    with pytest.raises(ValueError, match='Inconsistent scoring'):
        pair(rows)