"""Paired whole-weekend uncertainty intervals for the offline practice study."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd


def paired_intervals(events):
    rng = np.random.default_rng(20261216)
    rows = []
    for (timing, kind), group in events.groupby(['timing','format']):
        for metric in ('q_mae','pace_mae','finish_mae','loss','dnf_brier','win_brier','podium_brier'):
            scores = group.pivot(index=['year','round'],columns='arm',values=metric)
            if scores.isna().any(axis=1).ne(scores.isna().all(axis=1)).any():
                raise ValueError('Unmatched outcome coverage')
            scores = scores.dropna()
            if scores.empty:
                continue
            index = rng.integers(len(scores),size=(10000,len(scores)))
            for arm in scores.columns.drop('control'):
                delta = (scores[arm]-scores.control).to_numpy()
                low, high = np.quantile(delta[index].mean(axis=1),[.025,.975])
                rows.append(dict(timing=timing,format=kind,arm=arm,metric=metric,
                                 weekends=len(scores),delta=delta.mean(),low=low,high=high))
    return pd.DataFrame(rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    root = parser.parse_args().root
    paired_intervals(pd.read_csv(root/'events.csv')).to_csv(root/'intervals.csv',index=False,mode='x')
