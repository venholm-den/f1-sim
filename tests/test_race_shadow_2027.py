import json
from unittest.mock import patch

import pytest
from scripts import race_shadow_2027 as runner

CONTEXT = dict(year=2027, round=2, event='Saudi Arabian Grand Prix', race_start='2027-03-21T17:00Z')
TIMES = {'PRE':'2027-03-19T09:00Z', 'FP2':'2027-03-19T20:00Z', 'Q':'2027-03-20T20:00Z'}
FINAL = '2027-03-21T22:00Z'


def packet(stage):
    roster = json.loads(runner.REFERENCE.read_bytes())['teams']
    rows = []
    for i, code in enumerate([c for team in roster.values() for c in team], 1):
        row = dict(Driver=code, avg_finish=i, podium_chance=3/22, dnf_chance=.1)
        if stage == 'Q':
            row.update(qualifying=23-i, retirement=.14)
        else:
            row.update(form_avg_finish=11., form_podium_chance=3/22, form_dnf_chance=.13, estimated_grid=i)
            if stage == 'FP2':
                row.update(podium_grid=23-i)
        rows.append(row)
    return dict(CONTEXT, stage=stage, as_of=TIMES[stage], history_as_of='2027-03-18T18:00Z',
                fp1_start='2027-03-19T10:00Z', fp2_end='2027-03-19T19:00Z',
                fp3_start='2027-03-20T10:00Z', q_start='2027-03-20T17:00Z',
                q_end='2027-03-20T18:00Z', all_cause=stage=='Q', rows=rows)


def rehearsal(root):
    inbox, store = root/'inbox', root/'store'
    inbox.mkdir(parents=True)
    for stage, stamp in TIMES.items():
        (inbox/f'R02-{stage}.json').write_text(json.dumps(packet(stage)))
        with patch.object(runner, 'now', return_value=runner.instant(stamp)):
            report = runner.run(inbox, store)
            assert report['summary'][stage+('_all_cause' if stage=='Q' else '_fallback')]['waiting']==1
    rows = [dict(Driver=row['Driver'], actual_position=i, actual_dnf=int(i==22) if i!=21 else None)
            for i, row in enumerate(packet('Q')['rows'], 1)]
    result = dict(CONTEXT, final=True, published_at=FINAL, rows=rows)
    (inbox/'R02-result.json').write_text(json.dumps(result))
    with patch.object(runner, 'now', return_value=runner.instant(FINAL)):
        report = runner.run(inbox, store)
        assert len(report['captures']) == 3 and not report['activated']
        assert all(r['scores']['simulation']['known']==21 for r in report['captures'])
        assert report['summary']['Q_all_cause']['scored']==1
        assert report['summary']['Q_all_cause']['mean_vs_reference']['order_mae'] < 0
        assert report['summary']['PRE_fallback']['mean_vs_reference']['order_mae'] < 0
        assert report['summary']['PRE_fallback']['scored']==1
        assert report['summary']['FP2_fallback']['scored']==1
        saved = {p:p.read_bytes() for p in store.iterdir()}
        assert runner.run(inbox, store)==report
        assert saved == {p:p.read_bytes() for p in store.iterdir()}
    return report


def test_rehearsal(tmp_path):
    rehearsal(tmp_path)
    p = tmp_path/'store/R02-Q.json'
    p.write_bytes(p.read_bytes().replace(b'2027', b'2028'))
    with patch.object(runner,'now',return_value=runner.instant(FINAL)), pytest.raises(ValueError, match='Corrupt'):
        runner.run(tmp_path/'inbox', tmp_path/'store')


@pytest.mark.parametrize('bad', ['late','early','roster','future','history','sprint','naive'])
def test_reject_invalid_origin(tmp_path, bad):
    p = packet('FP2')
    stamp = TIMES['FP2']
    if bad=='late':
        stamp=p['fp3_start']
    if bad=='early':
        stamp=TIMES['PRE']
    if bad=='roster':
        p['rows'].pop()
    if bad=='future':
        p['rows'][0]['actual_position']=1
    if bad=='history':
        p['history_as_of']=p['fp1_start']
    if bad=='naive':
        p['as_of']=stamp[:-1]
    if bad=='sprint':
        p.update(round=1,event='Bahrain Grand Prix',race_start='2027-03-14T17:00Z')
    inbox = tmp_path/'inbox'
    inbox.mkdir()
    (inbox/f"R{p['round']:02d}-FP2.json").write_text(json.dumps(p))
    with patch.object(runner,'now',return_value=runner.instant(stamp)), pytest.raises(ValueError):
        runner.run(inbox,tmp_path/'store')
    assert not list((tmp_path/'store').glob('R*.json'))
