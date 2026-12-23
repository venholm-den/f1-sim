from datetime import datetime, timezone
import json

import pytest

from scripts import direct_shadow as direct
from scripts import fantasy_shadow_2027 as shadow


def test_exact_quote_and_duplicate_rejection():
    quote = [dict(asset_type='driver', code='A', price='9.2'),
             dict(asset_type='constructor', code='B', price='7.5')]
    pool = dict(drivers=[dict(code='A',price=9.2)], constructors=[dict(code='B',price=7.5)])
    direct.check_pool(pool, quote)
    for drivers in ([], pool['drivers'] * 2, [dict(code='A',price=9.3)], [dict(code='B',price=9.2)]):
        with pytest.raises(ValueError, match='roster or price'):
            direct.check_pool(dict(pool, drivers=drivers), quote)


def test_training_rejects_mutated_protocol(tmp_path, monkeypatch):
    (tmp_path/'protocol.json').write_text('{}')
    monkeypatch.setattr(direct,'ARCHIVE',tmp_path)
    with pytest.raises(ValueError, match='Changed'):
        direct.training_set(datetime.now(timezone.utc))


def test_no_cross_cohort_reuse(tmp_path, monkeypatch):
    monkeypatch.setitem(shadow.decisions.FANTASY_SCORING, 'season', 2027)
    shadow.publish(tmp_path/'suite.json', dict(cohort='simulation_form'))
    with pytest.raises(ValueError, match='new store'):
        shadow.tick(tmp_path, tmp_path, tmp_path, library=tmp_path)


def test_manifest_must_match_decision(tmp_path):
    directory = tmp_path/'outputs/app_runs/job/frozen'
    directory.mkdir(parents=True)
    (directory/'manifest.json').write_text(json.dumps({'context':{}}))
    source = dict(job_id='job', forecast_manifest_sha256='wrong')
    packet = dict(weekend={}, primary_stage='FP3', projections={'FP3':source})
    with pytest.raises(ValueError, match='Changed'):
        direct.frozen_inputs(tmp_path, tmp_path, packet)
