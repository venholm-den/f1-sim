"""Add a separately pinned Q specialist comparison to the offline race shadow runner."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import pandas as pd

from scripts import q_grid_calibration as calibration, race_shadow_2027 as race
from src import qualifying_specialist as specialist


def training():
    data, hashes = calibration.load(calibration.ARCHIVE)
    history = specialist.History()
    for key, group in data.groupby(['year','round']):
        if key[0] >= 2027:
            raise ValueError('Pre-season training history only')
        calibration.validate(group)
        history.observe(key, group.set_index('Driver').sort_index())
    return history, hashes


def forecast(capture, history):
    packet = capture['packet']
    if packet['stage'] != 'Q':
        raise ValueError('Q forecast required')
    table = pd.DataFrame(packet['rows']).set_index('Driver').sort_index()
    prediction = history.predict((packet['year'], packet['round']), table[race.FIELDS], table.qualifying)
    prediction['rank'] = specialist.conservative_order(prediction.avg_finish, table.qualifying)
    return prediction.rename_axis('Driver').reset_index().to_dict('records')


def score(entry, result, comparison):
    if comparison['result'] != race.digest(result) or comparison['capture'] != entry['parent']:
        raise ValueError('Q score does not match capture or result')
    predicted = pd.DataFrame(entry['rows']).set_index('Driver', verify_integrity=True)
    actual = pd.DataFrame(result['rows']).set_index('Driver', verify_integrity=True)
    if set(actual.index) != set(predicted.index):
        raise ValueError('Mismatched Q field')
    frame = predicted.join(actual)
    metrics = race.evaluate(frame)
    metrics['order_mae'] = (frame['rank']-frame.actual_position).abs().mean()
    keys = ('order_mae','finish_mae','podium_brier')
    return dict(capture=race.digest(entry), result=comparison['result'],
                scores={k:metrics[k] for k in keys},
                delta={arm:{k:metrics[k]-comparison['scores'][arm][k] for k in keys}
                       for arm in ('reference','ensemble','simulation')})


def run(inbox, store):
    history, hashes = training()
    report = race.run(inbox, store)
    folder = store/'qualifying'
    folder.mkdir(exist_ok=True)
    pins = dict(inputs=hashes, parent=report['pins'], files={
        p.name:sha256(p.read_bytes()).hexdigest() for p in
        (Path(__file__), Path(specialist.__file__), Path(calibration.__file__))})
    if not (folder/'suite.json').exists():
        race.append(folder/'suite.json', pins)
    if race.read(folder/'suite.json') != pins:
        raise ValueError('Qualifying suite changed. Use a new cohort.')
    summary = {}
    for item in report['captures']:
        if item['stage'] != 'Q':
            continue
        key = item['key']
        parent = race.read(store/(key+'.json'))
        target = folder/(key+'.json')
        output = folder/(key+'-score.json')
        result = inbox/(key[:-2]+'-result.json')
        stop = race.instant(parent['packet']['race_start'])
        if not target.exists():
            if output.exists():
                raise ValueError('Missing specialist capture')
            if result.exists() or 'scores' in item or race.now() >= stop:
                summary[key] = 'missed'
                continue
            rows = forecast(parent, history)
            stamp = race.now()
            if stamp >= stop or result.exists() or stamp < race.instant(parent['captured_at']):
                raise ValueError('Q prediction outside capture window')
            race.append(target, dict(parent=item['capture'], rows=rows, captured_at=stamp.isoformat(),
                                     suite=race.digest(pins)))
        entry = race.read(target)
        if (entry['parent'] != item['capture'] or entry['suite'] != race.digest(pins)
                or not race.instant(parent['captured_at']) <= race.instant(entry['captured_at']) < stop):
            raise ValueError('Invalid specialist capture')
        if 'scores' in item and result.exists():
            scored = score(entry, json.loads(result.read_bytes()), item)
            if not output.exists():
                race.append(output, scored)
            if race.read(output) != scored:
                raise ValueError('Changed specialist score')
        if output.exists():
            saved = race.read(output)
            if saved['capture'] != race.digest(entry) or saved['result'] != item.get('result'):
                raise ValueError('Unmatched Q score')
            summary[key] = saved['delta']
        else:
            summary[key] = 'waiting'
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inbox', type=Path)
    parser.add_argument('store', type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.inbox, args.store), indent=2))
