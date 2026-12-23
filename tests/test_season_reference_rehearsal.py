import json

import pytest

from scripts.season_reference_rehearsal import REFERENCE, validate
from scripts.joint_replay import estimates


def test_all_published_venues_resolve_and_conflicts_are_blocked():
    ref = json.loads(REFERENCE.read_text(encoding='utf8'))
    circuits = validate(ref)
    assert len(circuits) == 24
    assert circuits['bahrain'] == 1 and circuits['madring'] == 15
    ref['rounds'][0]['venue'] = 'Sepang'
    with pytest.raises(ValueError, match='venue'):
        validate(ref)


def test_direct_rolling_uses_only_current_timed_points():
    quote = [dict(code='A', asset_id='A', asset_type='driver', price=7, season=2026, round=4)]
    events = [dict(name=n, sprint=False) for n in ('First', 'Second')]
    evidence = dict(year=2026, round=4, event='First', timing='timed',
                    direct=dict(drivers=[dict(code='A', price=7, points=42)], constructors=[]))
    def run():
        return estimates(quote, [], events, evidence, arms=('direct',))['direct']
    assert [r['drivers'][0]['points'] for r in run()] == [42, 7]
    evidence['timing'] = 'stage_only'
    assert [r['drivers'][0]['points'] for r in run()] == [7, 7]
