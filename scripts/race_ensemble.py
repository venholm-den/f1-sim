"""Retrospective target-specific race ensemble on matched stages."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import pandas as pd

from scripts import early_race as early
from scripts import q_grid_calibration as calibration
from scripts.race_stage_benchmark import (HISTORY, HISTORY_SHA, OUTCOMES, baseline, evaluate,
                                          paired, verify)
from src.race_ensemble import COLUMNS, predict, slot_podium


def replay(data, grids, practice):
    history, scores, predictions, omitted = [], [], [], []
    for origin, race in data.groupby(['year', 'round'], sort=True):
        target = None
        for stage, group in race.groupby('session'):
            models = {arm:f.set_index('Driver').sort_index() for arm, f in group.groupby('arm')}
            if target is None:
                target = models['established'][OUTCOMES]
            if any(not f[OUTCOMES].equals(target) for f in models.values()):
                raise ValueError('Inconsistent stage outcomes')
            if origin[0] < 2025:
                continue
            if set(group['split']) != {'previously_seen_diagnostic'}:
                raise ValueError('Unexpected diagnostic split')
            meta = dict(year=int(origin[0]), round=int(origin[1]), session=stage, split='previously_seen_diagnostic')
            risk = models['all_cause_dnf_v2'].dnf_chance
            form = baseline(pd.DataFrame(index=target.index), history)
            arms = dict(prior_form=form, all_cause=models['all_cause_dnf_v2'][COLUMNS])
            if stage == 'Q':
                if origin not in grids:
                    omitted.append(meta)
                    continue
                q = grids[origin]
                if not q[OUTCOMES].equals(target):
                    raise ValueError('Q outcomes differ between archives')
                sim = q[COLUMNS]
                opts = dict(qualifying=q.grid_position)
                arms['slot'] = sim.assign(avg_finish=q.grid_position, podium_chance=slot_podium(q.grid_position))
                calibrated = predict(stage, sim, **opts)
                arms['q_calibration'] = calibrated.assign(dnf_chance=(sim.dnf_chance+.08413325248653426).clip(0,1))
            else:
                sim = models['established'][COLUMNS]
                previous = {k:f.grid_position for k,f in grids.items() if k < origin}
                pace = practice[origin] if stage == 'FP2' else None
                grid = early.estimate_grid(origin, stage, sim, previous, pace)
                opts = dict(form=form, estimated_grid=grid)
                arms['early_blend'] = early.predict(sim, form, grid)
                if stage == 'FP2':
                    before = early.estimate_grid(origin, stage, sim, previous, None)
                    opts['podium_grid'] = before
                    arms['without_extra_practice'] = early.predict(sim, form, before)
            candidate = predict(stage, sim, **opts, retirement=risk)
            arms.update(simulation=sim, ensemble=candidate, fallback=predict(stage, sim, **opts))
            predictions.append(candidate.assign(**meta).reset_index())
            for name, frame in arms.items():
                scores.append(dict(meta, arm=name, control='ensemble', **evaluate(frame.join(target))))
        history.append(target)
    return pd.DataFrame(scores), pd.concat(predictions, ignore_index=True), omitted


def run(output):
    info = json.loads(verify(HISTORY/'report.json', HISTORY_SHA).read_text())
    data = pd.read_csv(verify(HISTORY/'predictions.csv', info['artifact_sha256']['predictions.csv']))
    q, hashes = calibration.load(calibration.ARCHIVE)
    grids = {k:g.set_index('Driver').sort_index() for k,g in q.groupby(['year','round'])}
    events, predictions, omitted = replay(data, grids, early.practice_archive(info))
    matched = events[events.arm == 'ensemble']
    counts = matched.groupby('session').size().to_dict()
    if counts != {'PRE':34, 'FP2':28, 'Q':36}:
        raise ValueError('Unexpected matched race coverage')
    q_keys = set(grids) - set(zip(matched.year[matched.session == 'Q'], matched['round'][matched.session == 'Q']))
    output.mkdir(parents=True, exist_ok=False)
    events.to_csv(output/'events.csv', index=False)
    predictions.to_csv(output/'predictions.csv', index=False)
    pd.DataFrame(paired(events)).to_csv(output/'paired.csv', index=False)
    summary = events.groupby(['session','arm'])[['order_mae','finish_mae','podium_brier','dnf_brier']].mean()
    summary.to_csv(output/'summary.csv')
    paths = [Path(__file__), Path(early.__file__), Path(calibration.__file__), Path('src/race_ensemble.py'),
             Path('scripts/race_stage_benchmark.py'), *output.glob('*.csv')]
    protocol = dict(activated=False, history_sha256=HISTORY_SHA, qualifying=hashes, matched=counts,
                    missing_q=omitted, missing_risk=sorted(tuple(map(int, k)) for k in q_keys if k[0]>=2025),
                    hashes={str(p):sha256(p.read_bytes()).hexdigest() for p in paths})
    (output/'protocol.json').write_text(json.dumps(protocol, indent=2))
    print(summary.round(5).to_string())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    run(parser.parse_args().output)
