"""Offline 2027 race shadow inbox. No deployment, scheduler or network hooks."""
import argparse
from datetime import datetime, timezone, timedelta
from hashlib import sha256
import json
import os
from tempfile import TemporaryDirectory
from pathlib import Path

import pandas as pd

from scripts.race_stage_benchmark import evaluate
from src.race_ensemble import predict, slot_podium

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT/'data/season_reference/2027.json'
STAGES = ('PRE', 'FP2', 'Q')
FIELDS = ['avg_finish', 'podium_chance', 'dnf_chance']
METRICS = ('order_mae', 'finish_mae', 'podium_brier', 'dnf_brier')


def now():
    return datetime.now(timezone.utc)


def instant(value):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError('Explicit UTC offset required')
    return dt.astimezone(timezone.utc)


def encode(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(',', ':')).encode()


def digest(value):
    return sha256(encode(value)).hexdigest()


def append(path, record):
    body = dict(record=record, sha256=digest(record))
    with TemporaryDirectory(dir=path.parent) as tmp:
        entry = Path(tmp)/'record.json'
        entry.write_bytes(encode(body))
        os.link(entry, path)
    return body['sha256']


def read(path):
    body = json.loads(path.read_bytes())
    if body['sha256'] != digest(body['record']):
        raise ValueError(f'Corrupt shadow evidence {path.name}')
    return body['record']


def suite():
    paths = [REFERENCE, Path(__file__).resolve(), ROOT/'src/race_ensemble.py',
             ROOT/'scripts/race_stage_benchmark.py']
    return {str(p.relative_to(ROOT)):sha256(p.read_bytes()).hexdigest() for p in paths}


def check_event(packet, event):
    if (packet['year'], packet['round'], packet['event']) != (2027, event['round'], event['event']):
        raise ValueError('Event mismatch')
    race = instant(packet['race_start'])
    if abs((race.date() - datetime.fromisoformat(event['end']).date()).days) > 1:
        raise ValueError('Race start conflicts with the pinned season')
    return race


def window(packet, event):
    race = check_event(packet, event)
    fp1, q, finish = map(instant, (packet['fp1_start'], packet['q_start'], packet['q_end']))
    if not race-timedelta(days=5) < fp1 < q < finish < race:
        raise ValueError('Invalid session order')
    if packet['stage'] == 'PRE':
        return fp1-timedelta(days=7), fp1
    if packet['stage'] == 'FP2':
        if event['sprint'] or not fp1 < instant(packet['fp2_end']) < instant(packet['fp3_start']) < q:
            raise ValueError('Invalid FP2 weekend')
        return instant(packet['fp2_end']), instant(packet['fp3_start'])
    if packet['stage'] == 'Q':
        return finish, race
    raise ValueError('Unknown stage')


def forecast(payload, roster):
    stage = payload['stage']
    required = {'Driver', *FIELDS}
    if stage == 'Q':
        required.add('qualifying')
    else:
        required.update('form_'+key for key in FIELDS)
        required.add('estimated_grid')
        if stage == 'FP2':
            required.add('podium_grid')
    if payload['all_cause']:
        required.add('retirement')
    if any(set(row) != required for row in payload['rows']):
        raise ValueError('Unexpected stage inputs')
    table = pd.DataFrame(payload['rows']).set_index('Driver', verify_integrity=True).sort_index()
    if set(table.index) != roster:
        raise ValueError('Roster mismatch')
    table = table.astype(float)
    if table.isna().any().any():
        raise ValueError('Missing predictions')
    simulation = table[FIELDS]
    args = {c:table[c] for c in ('estimated_grid','podium_grid','qualifying','retirement') if c in table}
    if stage != 'Q':
        args['form'] = table[['form_'+c for c in FIELDS]].set_axis(FIELDS, axis=1)
    candidate = predict(stage, simulation.copy(), **args)
    arms = {}
    if stage == 'Q':
        reference = simulation.assign(avg_finish=table.qualifying, podium_chance=slot_podium(table.qualifying))
    else:
        reference = args['form']
    for name, frame in [('simulation', simulation), ('ensemble', candidate), ('reference', reference)]:
        if (not frame.index.equals(simulation.index) or not frame.avg_finish.between(1, len(roster)).all()
                or not frame.dnf_chance.between(0, 1).all() or not frame.podium_chance.between(0, 1).all()
                or abs(frame.podium_chance.sum() - 3) > .00001):
            raise ValueError('Invalid forecast')
        arms[name] = frame[FIELDS].rename_axis('Driver').reset_index().to_dict('records')
    return arms


def capture(packet, event, roster, stage, pins):
    start, stop = window(packet, event)
    if stage != packet['stage'] or not start <= instant(packet['as_of']) <= now() < stop:
        raise ValueError('Outside capture window')
    if not instant(packet['history_as_of']) < instant(packet['fp1_start']) or (
            instant(packet['history_as_of']) > instant(packet['as_of'])):
        raise ValueError('Invalid history cutoff')
    if type(packet['all_cause']) is not bool:
        raise ValueError('Define retirement source')
    arms = forecast(packet, roster)
    created = now()
    if created >= stop:
        raise ValueError('Deadline crossed while forecasting')
    return dict(packet=packet, arms=arms, pins=pins, captured_at=created.isoformat())


def score(record, result, event):
    race = check_event(result, event)
    if (race != instant(record['packet']['race_start']) or result['final'] is not True or
            not race < instant(result['published_at']) <= now()):
        raise ValueError('Final result unavailable or inconsistent')
    if any(set(r) != {'Driver', 'actual_position', 'actual_dnf'} for r in result['rows']):
        raise ValueError('Invalid result schema')
    outcomes = pd.DataFrame(result['rows']).set_index('Driver', verify_integrity=True)
    scores = {}
    for arm, rows in record['arms'].items():
        frame = pd.DataFrame(rows).set_index('Driver')
        if set(frame.index) != set(outcomes.index):
            raise ValueError('Incomplete result field')
        # Fully labelled races can return numpy integer counts. Persist native JSON numbers.
        scores[arm] = {k: v.item() if hasattr(v, 'item') else v
                       for k, v in evaluate(frame.join(outcomes)).items()}
    return dict(capture=digest(record), result=digest(result), scores=scores,
                vs_reference={key:scores['ensemble'][key]-scores['reference'][key] for key in METRICS},
                delta={key:scores['ensemble'][key]-scores['simulation'][key] for key in METRICS})


def run(inbox, store):
    if not inbox.is_dir() or inbox.resolve() == store.resolve():
        raise ValueError('Provide distinct inbox and archive paths')
    store.mkdir(parents=True, exist_ok=True)
    pins = suite()
    if not (store/'suite.json').exists():
        append(store/'suite.json', pins)
    if read(store/'suite.json') != pins:
        raise ValueError('Source drift. Use a separate cohort.')
    reference = json.loads(REFERENCE.read_bytes())
    roster = {driver for team in reference['teams'].values() for driver in team}
    report = dict(activated=False, pins=pins, captures=[], summary={})
    for event in reference['rounds']:
        prefix = f"R{event['round']:02d}"
        final = inbox/f'{prefix}-result.json'
        result = json.loads(final.read_bytes()) if final.exists() else None
        for stage in STAGES:
            key = f'{prefix}-{stage}'
            source, target = inbox/f'{key}.json', store/f'{key}.json'
            output = store/f'{key}-score.json'
            if not target.exists():
                if output.exists():
                    raise ValueError('Missing capture')
                if not source.exists():
                    continue
                if result is not None:
                    raise ValueError('Cannot capture after result arrival')
                append(target, capture(json.loads(source.read_bytes()), event, roster, stage, pins))
            record = read(target)
            packet = record['packet']
            start, stop = window(packet, event)
            if (record['pins'] != pins or packet['stage'] != stage or
                    not start <= instant(packet['as_of']) <= instant(record['captured_at']) < stop):
                raise ValueError('Invalid archived capture')
            if source.exists() and digest(json.loads(source.read_bytes())) != digest(packet):
                raise ValueError('Changed input for existing capture')
            if result is not None:
                scored = score(record, result, event)
                if not output.exists():
                    append(output, scored)
                elif read(output) != scored:
                    raise ValueError('Changed result or score')
            item = dict(stage=stage, key=key, all_cause=packet['all_cause'], capture=digest(record))
            if output.exists():
                scored = read(output)
                if scored['capture'] != digest(record):
                    raise ValueError('Unmatched score')
                item.update(scored)
            report['captures'].append(item)
    for stage in STAGES:
        for risk in (False, True):
            rows = [r for r in report['captures'] if r['stage'] == stage and r['all_cause'] == risk]
            done = [r['delta'] for r in rows if 'delta' in r]
            name = stage + ('_all_cause' if risk else '_fallback')
            report['summary'][name] = dict(scored=len(done), waiting=len(rows)-len(done),
                mean_delta=pd.DataFrame(done).mean().to_dict() if done else {},
                mean_vs_reference=pd.DataFrame([r['vs_reference'] for r in rows if 'vs_reference' in r])
                    .mean().to_dict() if done else {})
    path = store/f'review-{digest(report)}.json'
    if not path.exists():
        append(path, report)
    if read(path) != report:
        raise ValueError('Review changed')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inbox', type=Path)
    parser.add_argument('store', type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.inbox, args.store)['summary'], indent=2))
