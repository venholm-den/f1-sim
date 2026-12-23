"""Post-hoc fixed-mix comparator to isolate the incremental effect of learning weights."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

import pandas as pd

from scripts.hybrid_fantasy import YEARS, unified


def run(root, output):
    items, sources = unified.archive(root / 'replay_input')
    assets = pd.read_csv(root / 'assets.csv')
    assets['equal'] = .5 * (assets.direct + assets.form)
    lookup = assets.set_index(['year','round','kind','code'], verify_integrity=True).equal
    for key, item in items.items():
        if item['timing'] == 'timed':
            for kind, group in item['direct'].items():
                for asset in group:
                    asset['points'] = float(lookup[(*key, kind, asset['code'])])
    output.mkdir(parents=True, exist_ok=False)
    file = output/'forecasts.json'
    file.write_text(json.dumps(list(items.values()), allow_nan=False))
    protocol = dict(activated=False, sources=sources, slots={'direct':'equal','control':'direct','form':'form'},
                    forecasts=unified.digest(file), inputs={str(p):unified.digest(p) for p in [
                        Path(__file__), root/'assets.csv', root/'replay_input/protocol.json', root/'events.csv']})
    (output/'protocol.json').write_text(json.dumps(protocol, indent=2))
    with ProcessPoolExecutor(3) as pool:
        rows = [row for season in pool.map(unified.replay, YEARS, [output]*3) for row in season]
    for row in rows:
        slot, horizon = row['policy'].split('_')
        row['policy'] = protocol['slots'][slot] + '_' + horizon
    index = ['year','round','event','timing']
    scores = pd.DataFrame(rows).pivot(index=index, columns='policy', values='net')
    study = pd.read_csv(root/'events.csv').set_index(index)
    for name in ('form_1','form_3','direct_1','direct_3'):
        pd.testing.assert_series_equal(scores[name], study[name])
    for width in ('1','3'):
        scores['adaptive_vs_equal_'+width] = study['hybrid_'+width] - scores['equal_'+width]
    scores.to_csv(output/'events.csv')
    (output/'replay.json').write_text(json.dumps(dict(protocol, decisions=rows), allow_nan=False))
    assets['equal_mae'] = (assets.equal-assets.actual).abs()
    mae = assets.groupby(['year','round','format','kind']).equal_mae.mean().groupby(level=['format','kind']).mean()
    mae.to_csv(output/'mae.csv')
    print(mae, scores.groupby(level='year').sum().to_string(), scores.sum(), sep='\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    run(args.root, args.output)
