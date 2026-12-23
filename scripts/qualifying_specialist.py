"""Replay qualifying specialist against slot, simulation and ensemble baselines."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import pandas as pd

from scripts import q_grid_calibration as calibration
from scripts.race_stage_benchmark import evaluate, paired, HISTORY, HISTORY_SHA, verify, OUTCOMES
from src.race_ensemble import COLUMNS, predict, slot_podium
from src.qualifying_specialist import History, conservative_order


def replay(data, risks):
    history = History()
    scores, predictions = [], []
    for origin, raw in data.groupby(['year','round']):
        calibration.validate(raw)
        frame = raw.set_index('Driver').sort_index()
        if origin[0] >= 2025:
            q = frame.grid_position
            sim = frame[COLUMNS]
            if origin in risks:
                risk = risks[origin]
                if not risk[OUTCOMES].equals(frame[OUTCOMES]):
                    raise ValueError('Retirement and qualifying archives disagree')
                sim = sim.assign(dnf_chance=risk.dnf_chance)
            specialist = history.predict(origin, sim, q)
            order = conservative_order(specialist.avg_finish, q)
            meta = dict(year=int(origin[0]), round=int(origin[1]), session='Q',
                        split='matched' if origin in risks else 'additional')
            predictions.append(specialist.assign(**meta, conservative_rank=order, prior_races=len(history.keys)).reset_index())
            ensemble = predict('Q', sim, qualifying=q, retirement=sim.dnf_chance)
            slot = sim.assign(avg_finish=q, podium_chance=slot_podium(q))
            for name, model in [('simulation', sim), ('slot', slot), ('ensemble', ensemble),
                                ('specialist', specialist)]:
                metrics = evaluate(model.join(frame[OUTCOMES]))
                scores.append(dict(**meta, arm=name, control='specialist', **metrics))
            hybrid = evaluate(specialist.join(frame[OUTCOMES]))
            hybrid['order_mae'] = (order-frame.actual_position).abs().mean()
            scores.append(dict(**meta, arm='conservative', control='specialist', **hybrid))
        history.observe(origin, frame)
    return pd.DataFrame(scores), pd.concat(predictions, ignore_index=True)


def run(output):
    data, hashes = calibration.load(calibration.ARCHIVE)
    report = json.loads(verify(HISTORY/'report.json', HISTORY_SHA).read_text())
    risk = pd.read_csv(verify(HISTORY/'predictions.csv', report['artifact_sha256']['predictions.csv']))
    risk = risk[(risk.session == 'Q') & (risk.arm == 'all_cause_dnf_v2')]
    lookup = {key:frame.set_index('Driver').sort_index() for key,frame in risk.groupby(['year','round'])}
    events, predictions = replay(data, lookup)
    if events.query("split == 'matched' and arm == 'specialist'").shape[0] != 36:
        raise ValueError('Unexpected matched coverage')
    metrics = ['order_mae','finish_mae','podium_brier']
    summary = events.groupby(['split','arm'])[metrics].mean()
    uncertainty = pd.DataFrame([*paired(events), *paired(events.assign(control="conservative"))])
    output.mkdir(parents=True, exist_ok=False)
    summary.to_csv(output/'summary.csv')
    events.to_csv(output/'events.csv', index=False)
    predictions.to_csv(output/'predictions.csv', index=False)
    uncertainty[uncertainty.metric.isin(metrics)].to_csv(output/'paired.csv', index=False)
    files = [Path(__file__), Path('src/qualifying_specialist.py'), Path('src/race_ensemble.py'),
             Path(calibration.__file__), Path('scripts/race_stage_benchmark.py'), *output.glob('*.csv')]
    protocol = dict(activated=False, history=HISTORY_SHA, qualifying=hashes,
                    source_and_outputs={str(f):sha256(f.read_bytes()).hexdigest() for f in files})
    (output/'protocol.json').write_text(json.dumps(protocol, indent=2))
    print(summary.to_string())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    run(parser.parse_args().output)
