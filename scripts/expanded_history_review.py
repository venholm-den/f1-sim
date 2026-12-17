from pathlib import Path
import hashlib
import json
import pandas as pd
import numpy as np
import inspect
import ast
from src.app_services.fantasy_decisions import transfer_comparison, review_lineups


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()



def summarize(root):
    runs = [root/'check01', root/'seed123', root/'seed777']
    reports = [json.loads((r/'report.json').read_text()) for r in runs]
    if [r['seed'] for r in reports] != [42,123,777]:
        raise ValueError('Unexpected seeds')
    for key in ('simulations','sources','market_sources','skipped','script_sha256'):
        if any(r[key] != reports[0][key] for r in reports):
            raise ValueError(f'Run input differs: {key}')
    if sha(Path('scripts/expanded_history.py')) != reports[0]['script_sha256']:
        raise ValueError('Replay code changed')
    def cohort(report):
        return [{k:v for k,v in x.items() if k!='lineups'} for x in report['weekends']]
    if any(cohort(r) != cohort(reports[0]) for r in reports):
        raise ValueError('Held teams or checkpoints differ across seeds')
    raw = pd.concat([pd.read_csv(p/'lineups.csv').assign(seed=r['seed']) for r,p in zip(reports,runs)])
    raw = raw[raw.policy.isin(['Paid transfers allowed','Free transfers'])].copy()
    raw['choice'] = raw.apply(lambda row: str((sorted(ast.literal_eval(row.assets)),row.boost)),axis=1)
    keys = ['timing','format','policy']
    events = raw.groupby(keys+['year','round','stage','event']).agg(
        gain=('gain','mean'),seeds=('seed','nunique'),choices=('choice','nunique'),worst=('gain','min'),best=('gain','max')).reset_index()
    if not events.seeds.eq(3).all() or len(raw)!=3*len(events):
        raise ValueError('Missing or duplicate paired rows')
    table = raw.groupby(keys+['seed']).gain.mean().unstack()
    summary = events.groupby(keys).agg(n=('gain','size'),mean=('gain','mean'),
                     changed=('choices',lambda s:int((s>1).sum())),wins=('gain',lambda s:int((s>0).sum())),
                     losses=('gain',lambda s:int((s<0).sum()))).join(table)
    rng=np.random.default_rng(20261216)
    for key,frame in events.groupby(keys):
        low,high = np.quantile(rng.choice(frame.gain, size=(10000,len(frame))).mean(axis=1),[.025,.975])
        summary.loc[key,'low']=low
        summary.loc[key,'high']=high
    print(summary.round(2).to_string())
    events.to_csv(root/'paired_weekends.csv',index=False,mode='x')
    summary.to_csv(root/'seed_summary.csv',mode='x')
    with (root/'evidence.json').open('x') as stream:
        json.dump({'script_sha256':reports[0]['script_sha256'],'modules':{f.__name__:hashlib.sha256(inspect.getsource(f).encode()).hexdigest() for f in [transfer_comparison,review_lineups]},'outputs':{str(p):sha(p) for d in runs for p in d.iterdir() if p.is_file()}},stream,indent=2)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Compare the three reconstructed history seeds.')
    parser.add_argument('root',type=Path)
    summarize(parser.parse_args().root)

