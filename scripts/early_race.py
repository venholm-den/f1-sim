"""Offline PRE and FP2 replay. Current Q, later practice and race outcomes excluded."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.race_stage_benchmark import HISTORY, HISTORY_SHA, OUTCOMES, baseline, evaluate, paired, verify

Q_FILE = Path('outputs/prediction_audit/20261121-tyre-penalties/components.csv')
Q_SHA = '12dcf0bbbddc51fd5ef2d5c8e750a3646ca0b89382548ba15d6852e9e7412318'


def practice_pace(laps):
    clean = laps[laps.CleanPushLap.eq(True) & laps.LapTimeSeconds.gt(0)]
    # A few quick laps reduce the effect of a single outlier or a heavy fuel run.
    return clean.groupby('Driver').LapTimeSeconds.apply(lambda a: a.nsmallest(3).median())


def practice_archive(info):
    data = {}
    for item in info['input_sources']:
        file = Path(item['path'])
        if '_FP2' not in str(file) or file.name != 'laps.csv.gz':
            continue
        laps = pd.read_csv(verify(file, item['sha256']))
        (year, rnd, session), = laps[['Year', 'Round', 'Session']].drop_duplicates().itertuples(index=False, name=None)
        if session != 'FP2' or (year, rnd) in data:
            raise ValueError('Mismatched practice inputs')
        data[year, rnd] = practice_pace(laps)
    return data


def estimate_grid(origin, session, simulation, previous_q, practice):
    if session not in ('PRE', 'FP2') or any(key >= origin for key in previous_q):
        raise ValueError('Unexpected stage or qualifying history cutoff')
    if session == 'PRE' and practice is not None:
        raise ValueError('Practice cannot enter PRE')
    n = len(simulation)
    sim_rank = simulation.avg_finish.rank()
    recent = [1 + (previous_q[k]-1)*(n-1)/(len(previous_q[k])-1) for k in sorted(previous_q)[-5:]]
    history = pd.concat([sim_rank, *recent], axis=1).reindex(simulation.index)
    predicted = history.mean(axis=1)
    if practice is not None:
        ranks = practice.reindex(predicted.index).rank()
        if ranks.count() > 1:
            scaled = 1 + (ranks-1)*(n-1)/(ranks.count()-1)
            predicted = (2*predicted + scaled.fillna(predicted))/3
    return predicted


def predict(simulation, form, grid):
    """Blend ranks and use an exponential podium curve with exactly three slots."""
    podium = np.exp(-(grid.rank()-1)/4)
    podium *= 3/podium.sum()
    return pd.DataFrame(dict(avg_finish=(simulation.avg_finish + form.avg_finish + 2*grid)/4,
                             podium_chance=(simulation.podium_chance + form.podium_chance + 2*podium)/4,
                             dnf_chance=.25*simulation.dnf_chance + .75*form.dnf_chance))


def replay(data, qualifying, practice):
    rows, predictions, history = [], [], []
    for origin, race in data.groupby(['year', 'round'], sort=True):
        prior_q = {k:v for k,v in qualifying.items() if k < origin}
        target = None
        for stage, group in race.groupby('session'):
            models = {arm:f.set_index('Driver').sort_index() for arm, f in group.groupby('arm')}
            if target is None:
                target = models['established'][OUTCOMES]
            if any(not frame[OUTCOMES].equals(target) for frame in models.values()):
                raise ValueError('Mismatched outcome sets')
            if stage == 'Q':
                continue
            meta = dict(year=origin[0], round=origin[1], session=stage, split=group['split'].iat[0])
            sim = models['established'][['avg_finish','podium_chance','dnf_chance']]
            form = baseline(pd.DataFrame(index=sim.index), history)
            pace = practice[origin] if stage == 'FP2' else None
            grid = estimate_grid(origin, stage, sim, prior_q, pace)
            candidate = predict(sim, form, grid)
            models['early_blend'] = candidate.join(target)
            models['prior_form'] = form.join(target)
            no_q = estimate_grid(origin, stage, sim, {}, pace)
            models['without_prior_q'] = predict(sim, form, no_q).join(target)
            if stage == 'FP2':
                before = estimate_grid(origin, stage, sim, prior_q, None)
                models['without_extra_practice'] = predict(sim, form, before).join(target)
            predictions.append(candidate.assign(**meta, estimated_grid=grid,
                                                 practice_seconds=np.nan if pace is None else pace, prior_q_count=min(5,len(prior_q))).reset_index())
            for name, frame in models.items():
                rows.append(dict(meta, arm=name, control='established', **evaluate(frame)))
        history.append(target)
    return pd.DataFrame(rows), pd.concat(predictions, ignore_index=True)


def run(output):
    info = json.loads(verify(HISTORY/'report.json', HISTORY_SHA).read_text())
    data = pd.read_csv(verify(HISTORY/'predictions.csv', info['artifact_sha256']['predictions.csv']))
    q = pd.read_csv(verify(Q_FILE, Q_SHA))
    qualifying = {}
    for key, group in q.groupby(['year','round']):
        if group.Driver.duplicated().any() or sorted(group.grid_position) != list(range(1,len(group)+1)):
            raise ValueError('Incomplete qualifying history')
        qualifying[key] = group.set_index('Driver').grid_position
    events, predictions = replay(data, qualifying, practice_archive(info))
    summary = pd.DataFrame(paired(events))
    versus_form = pd.DataFrame(paired(events.assign(control='prior_form')))
    output.mkdir(parents=True, exist_ok=False)
    for name, frame in [('events', events), ('paired', summary), ('vs_form', versus_form), ('predictions', predictions)]:
        frame.to_csv(output/(name+'.csv'), index=False)
    protocol = dict(activated=False, history_sha256=HISTORY_SHA, qualifying_sha256=Q_SHA,
                    bootstrap_seed=20261218, draws=5000,
                    hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                            for p in [Path(__file__), Path('scripts/race_stage_benchmark.py'), *output.glob('*.csv')]})
    (output/'protocol.json').write_text(json.dumps(protocol, indent=2))
    print(summary.pivot(index=['split','session','arm','races'],columns='metric',values='score').round(5).to_string())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    run(parser.parse_args().output)
