import json
from pathlib import Path
import subprocess
import sys


def test_bahrain_rehearsal_captures_and_scores_each_timing_scenario(tmp_path):
    root = Path(__file__).resolve().parents[1]
    output = tmp_path / 'bahrain'
    run = subprocess.run([sys.executable, '-m', 'scripts.bahrain_rehearsal', '--output', str(output),
                          '--simulations', '100'], cwd=root, capture_output=True, text=True, timeout=180)
    assert run.returncode == 0, run.stdout + run.stderr
    report = json.loads((output / 'rehearsal_report.json').read_text())
    assert report['rehearsal'] == 'bahrain-2027-synthetic'
    assert report['cutoff'] == '2027-03-13T11:45:00+00:00'
    stages = {case: detail['stage_at_cutoff'] for case, detail in report['cases'].items()}
    assert stages == {'timely_sq': 'SQ', 'late_sq': 'FP1', 'incomplete_sq': 'FP1', 'stale_quote': 'FP1',
                      'timely_fia': 'FIA', 'fia_seen_at_lock': 'SQ'}
    assert report['cases']['timely_fia']['sprint_grid']['pit_lane_starts'] == ['D22']
    assert report['cases']['stale_quote']['stale_quote'] == 'blocked_then_saved_after_refresh'
    for case, detail in report['cases'].items():
        assert detail['retry'] == 'already_saved'
        assert detail['locked_capture'] == 'blocked'
        assert set(detail['reconciled_points']) - {'Boost only'} == {'Keep', 'Free transfers', 'Paid transfers allowed'}
        packet = json.loads((output / detail['decision']).read_text())
        assert packet['selected_action'] == 'Keep'
        report_json = json.loads((output / case / 'scorecard' / 'report.json').read_text())
        assert report_json['weekends'][0]['decisions'][0]['selected_action'] == 'Keep'
        actual, = report_json['weekends'][0]['saved_recommendations']
        assert actual['points'] == detail['reconciled_points']['Keep']
        assert actual['by_cutoff'] and actual['fresh_quote']
        assert packet['saved_at'] == report['cutoff']
        assert (output / case / 'scorecard' / 'report.html').is_file()
