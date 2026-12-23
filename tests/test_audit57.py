import json

import pandas as pd
import pytest

from scripts import audit57 as check


@pytest.fixture
def source(tmp_path):
    if not check.BASE.exists():
        pytest.skip('Archived 2026 inputs not installed')
    control = check.collect([])[0][check.CONTROL]
    candidate = [dict(r, policy='trial') for r in control]
    (tmp_path/'replay.json').write_text(json.dumps(dict(decisions=control + candidate)))
    return tmp_path


def test_scores(source):
    output = source/'result'
    annual = check.compare(output, [source])
    assert annual.at['trial', 2026] == 5607
    assert annual.at['trial', 'delta'] == 0
    assert len(pd.read_csv(output/'lineups.csv')) == 46
    assert len(pd.read_csv(output/'events.csv')) == 71


@pytest.mark.parametrize(('index', 'field', 'value', 'reason'), [
    (0, 'net', 0, 'Control drift'),
    (-1, 'net', 0, 'net score'),
    (-1, 'start', {}, 'continuity'),
    (-1, 'round', 22, 'repeated'),
    (-1, 'timing', 'unknown', 'timing drift'),
])
def test_reject_drift(source, index, field, value, reason):
    path = source/'replay.json'
    data = json.loads(path.read_bytes())
    data['decisions'][index][field] = value
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match=reason):
        check.compare(source/'result', [source])
    assert not (source/'result').exists()

