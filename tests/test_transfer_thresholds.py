import pandas as pd
import pytest

from scripts.transfer_thresholds import select, summarize, load_runs


def test_votes_require_net_margin_and_same_boost():
    keeps = [dict(assets=['X', 'B'], boost='B', projected=100)] * 3
    picks = [dict(assets=['A', 'B'], boost='B', projected=110),
             dict(assets=['B', 'A'], boost='B', projected=111),
             dict(assets=['A', 'B'], boost='A', projected=150)]
    assert select(picks, keeps, 1, 10) == 0
    assert select(picks, keeps, 2, 10) == 0
    assert select(picks, keeps, 3, 10) is None
    assert select(picks, keeps, 2, 11) is None
    picks[2]['boost'] = 'B'
    assert select(picks, keeps, 3, 10) == 0


def test_primary_does_not_substitute_another_seed():
    keeps = [dict(assets=['X'], boost='X', projected=100)] * 3
    picks = [keeps[0]] + [dict(assets=['Y'], boost='Y', projected=140)] * 2
    assert select(picks, keeps, 1, 10) is None
    assert select(picks, keeps, 2, 10) == 1


@pytest.mark.parametrize('dev_gain, winner', [(1, 3), (-1, 0), (0, 0)])
def test_selection_ignores_later_and_untimed_scores(dev_gain, winner):
    rows = [dict(format='Standard', timing=timing, policy='Free transfers',
                 split=split, votes=votes, margin=0, acted=bool(votes), gain=gain if votes else 0)
            for timing, split, gain in [('timed', 'development', dev_gain),
                                        ('timed', 'evaluation', -1000 * dev_gain),
                                        ('stage_only', 'development', -1000 * dev_gain)]
            for votes in (0, 3)]
    summary = summarize(pd.DataFrame(rows))
    selected = summary[summary.selected]
    assert selected.votes.tolist() == [winner, winner]
    assert set(selected.timing) == {'timed'}


def test_hash_mismatch_fails_before_selection(tmp_path):
    (tmp_path / 'evidence.json').write_text('{"outputs":{}}')
    (tmp_path / 'check01').mkdir()
    (tmp_path / 'check01/report.json').write_text('{}')
    with pytest.raises(ValueError, match='Unverified'):
        load_runs(tmp_path)
