"""Build the portable evidence panel and paired opening forecasts, excluding actual outcomes."""
from hashlib import sha256
import json
from pathlib import Path

import pandas as pd

WEB = Path('portable_app/web')
INPUTS = {
    'early_race/r2/paired.csv': '056eafc5b96c1f1350557c41e4a84164fd1734152643e8b4b8cbbb0a6b4dbfe8',
    'hybrid_fantasy/r1/assets.csv': 'dec0f3593942c1bed491cc7ad498dca00dd0d3002adae2abc0a614ef671e4778',
    'unified_hybrid/r1/events.csv': 'f6ee00cacea7fcde88ac71504c1c6b7f8b81b991059e69334bc3dd5c003c11c0',
    'matched_transfers/r2/summary.csv': '09a753681a530c127ff1a9f066535cfdfdb1122f76be5d68e9ca0302aaccd5ff',
    'q_grid_calibration/r4/summary.csv': '4372094a7d272af36629eb35cf5ec9d3eac05d17b0e5c2b881f716988753a4c1',
}


def read(name):
    file = Path('outputs') / name
    if sha256(file.read_bytes()).hexdigest() != INPUTS[name]:
        raise ValueError(f'Unexpected research snapshot {name}')
    return pd.read_csv(file, encoding='utf8', float_precision='round_trip')


def opening(direct):
    assets = read('hybrid_fantasy/r1/assets.csv')
    selected = assets[(assets.year == 2026) & (assets['round'] == direct['round'])]
    form = {}
    for kind in ('drivers', 'constructors'):
        rows = selected[selected.kind == kind].set_index('code', verify_integrity=True)
        if {a['code']: a['points'] for a in direct[kind]} != rows.direct.to_dict():
            raise ValueError('Direct projections differ from the replay')
        form[kind] = {a['code']: dict(price=a['price'], direct=a['points'], points=rows.at[a['code'], 'form'])
                      for a in direct[kind]}
    return form


def season():
    events = read('unified_hybrid/r1/events.csv')
    rows = []
    for model, label in [('opening_3', 'Opening consensus'), ('consensus_3', 'Three-week consensus'),
                         ('equal_3', '50:50 hybrid'), ('form_3', 'Historical form'), ('direct_3', 'Direct')]:
        yearly = events.groupby('year')[model].sum()
        detail = ' · '.join(f'{year} {score:,.0f}' for year, score in yearly.items())
        rows.append(dict(name=label, value=f'{yearly.sum():,.0f} pts', detail=detail))
    timed = events.timing.eq('timed').sum()
    return dict(title='Fantasy · three-week planning', rows=rows,
                note=f'{timed} of {len(events)} weekends had timed projections. Others used form. '
                     'Consensus compares moves under both models. The opening rule gained 237 over the hybrid, '
                     'including 296 in 2024. The example selector changes projections only.')


def transfers():
    data = read('matched_transfers/r2/summary.csv')
    row = data[(data['format'] == 'All') & (data.policy == 'consensus')].iloc[0]
    rows = []
    for arm, label in [('keep', 'Keep'), ('form', 'Form'), ('direct', 'Direct')]:
        low, high = row[arm+'_lo'], row[arm+'_hi']
        rows.append(dict(name='Consensus vs '+label, value=f"{row['vs_'+arm]:+.2f} pts",
                         detail=f'95% interval {low:+.2f} to {high:+.2f}' +
                                (' · uncertain advantage' if low <= 0 <= high else '')))
    return dict(title='Transfers · average gain per lock', rows=rows,
                note=f'{row.locks} matched teams before chips, after fees. Consensus picks the move with '
                     'the best worst-case gain across Direct and form. Intervals resample weekends.')


def early():
    data = read('early_race/r2/paired.csv')
    selected = data[(data['split'] == 'previously_seen_diagnostic') & (data.arm == 'early_blend')]
    rows = []
    for stage in ('PRE', 'FP2'):
        for metric, label in [('order_mae', 'order error'), ('podium_brier', 'podium Brier'),
                              ('dnf_brier', 'retirement Brier')]:
            row, = selected[(selected.session == stage) & (selected.metric == metric)].itertuples()
            rows.append(dict(name=f'{stage} {label}', value=f'{row.score:.4f}',
                             detail=f'{row.races} races · simulation {row.score-row.delta:.4f} · '
                                    f'95% interval for change {row.low:+.4f} to {row.high:+.4f}'))
    return dict(title='Race · early forecasts', rows=rows,
                note='Lower is better. Only FP2 uses practice pace. PRE podium improvement remains uncertain.')


def qualifying():
    data = read('q_grid_calibration/r4/summary.csv').set_index('arm')
    rows = [dict(name=label, value=f"{data.at['calibrated', key]:.4f}",
                 detail=f"Simulation {data.at['simulator', key]:.4f}")
            for key, label in [('finish_mae', 'Finish error'), ('podium_brier', 'Podium Brier'),
                               ('threshold_rps', 'Threshold RPS'), ('dnf_brier', 'Retirement Brier')]]
    return dict(title='Qualifying · calibrated estimates', rows=rows,
                note='37 historical races. Lower is better. Combined probability error rose on three later captures.')


def bundle():
    direct = json.loads((WEB/'strategy_models.json').read_text(encoding='utf8'))['direct']
    report = dict(message='Archived comparisons · experimental only. No live changes.',
                  sections=[season(), transfers(), early(), qualifying()])
    return dict(event=direct['event'], round=direct['round'], form=opening(direct), report=report, sources=INPUTS)


if __name__ == '__main__':
    payload = bundle()
    with (WEB/'strategy_research.json').open('x', encoding='utf8') as file:
        json.dump(payload, file, indent=2, allow_nan=False)
