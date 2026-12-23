import json
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts import qualifying_shadow_2027 as specialist, race_shadow_2027 as race
from scripts.fantasy_shadow_2027 import publish
from src.app_services import validation_2027 as ui


def test_pending_is_read_only(tmp_path):
    report = ui.dashboard(tmp_path, tmp_path)
    assert report['sections'][-1]['rows'][0]['value'] == 'Hold'
    assert len(report['sections']) == 3 and not list(tmp_path.iterdir())


def test_qualifying_with_frozen_history(tmp_path):
    event = json.loads(race.REFERENCE.read_bytes())['rounds'][1]
    roster = json.loads(race.REFERENCE.read_bytes())['teams']
    codes = [c for team in roster.values() for c in team]
    race_start = '2027-03-21T17:00Z'
    stamp = '2027-03-20T21:00Z'
    final = '2027-03-21T22:00Z'
    context = dict(year=2027, round=2, event=event['event'], race_start=race_start)
    payload = dict(context, stage='Q', fp1_start='2027-03-19T11:00Z', q_start='2027-03-20T17:00Z',
                   q_end='2027-03-20T18:00Z', as_of=stamp, history_as_of='2027-03-18T10:00Z',
                   all_cause=False, rows=[dict(Driver=c, avg_finish=i, podium_chance=3/22,
                                               dnf_chance=.12, qualifying=i) for i,c in enumerate(codes,1)])
    inbox = tmp_path/'inbox'
    inbox.mkdir()
    store = tmp_path/'outputs/race_shadow_2027/test'
    (inbox/'R02-Q.json').write_text(json.dumps(payload))
    # The production trainer requires the local pinned historical archive.
    if not specialist.calibration.ARCHIVE.exists():
        pytest.skip('No local training archive')
    with patch.object(race,'now',return_value=race.instant(stamp)):
        assert specialist.run(inbox, store) == {'R02-Q':'waiting'}
    result = dict(context, published_at=final, final=True,
                  rows=[dict(Driver=c, actual_dnf=0, actual_position=i) for i,c in enumerate(codes,1)])
    (inbox/'R02-result.json').write_text(json.dumps(result))
    with patch.object(race,'now',return_value=race.instant(final)):
        scored = specialist.run(inbox, store)
        assert 'reference' in scored['R02-Q']
        assert specialist.run(inbox, store) == scored
    with patch.object(ui,'utc_now',return_value=race.instant(final)):
        report = ui.dashboard(tmp_path,tmp_path)
        assert report['sections'][0]['rows'][-1]['name'] == 'Q specialist'
        assert report['sections'][0]['rows'][-1]['value'] == '1 scored'
        (store/'R02-Q-score.json').write_text('{}')
        assert ui.dashboard(tmp_path,tmp_path)['sections'][0]['rows'][0]['value'] == 'Review required'


def test_fantasy_grouping_and_link(tmp_path):
    store = tmp_path/'outputs/fantasy_shadow_2027/direct1'
    publish(store/'suite.json', dict(cohort='direct_form', files={'test':'a'*64},rules={'drivers':5}))
    packet = dict(weekend=dict(season=2027, round=2, sprint=False, lock='2027-03-20T17:00Z'),
                  stage='FP3', slot='T1', captured='2027-03-20T16:43Z')
    path = store/'R02-T1.json'
    publish(path,packet)
    stamp = race.instant('2027-03-21T22:00Z')
    with patch.object(ui, 'utc_now', return_value=stamp):
        assert ui.dashboard(tmp_path,tmp_path)['sections'][1]['rows'][0]['value'] == 'Pending'
        score = dict(stage='FP3', slot='T1', round=2, scored=stamp.isoformat(),
                     scores={'Consensus':dict(points=100, gain=-4), 'Keep':dict(points=104)})
        publish(store/'scores'/path.name,dict(score, capture=ui.sha256(path.read_bytes()).hexdigest()))
        report = ui.dashboard(tmp_path,tmp_path)
        assert len(report['sections']) == 3
        assert report['sections'][1]['note'].startswith('Direct')
        assert report['sections'][1]['rows'][0]['value'] == '-4.00 pts'
        publish(store/'R02-T2.json', dict(packet,slot='T2'))
        publish(store/'scores/R02-T2.json',dict(score,slot='T2', capture='unmatched'))
        assert ui.dashboard(tmp_path,tmp_path)['sections'][1]['rows'][0]['value'] == 'Review required'
