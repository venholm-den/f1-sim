from copy import deepcopy

import pytest

from scripts.p13_chip_paths import TRIPLE, cases, force, summarize


def test_only_unused_timed_ordinary_opportunities():
    rows = [dict(round=n, start=dict(used=used), timing=status, chip=chip)
            for n, (used, status, chip) in enumerate([
                ([], "missing", None), ([], "timed", None),
                ([], "timed", TRIPLE), ([TRIPLE], "timed", None)], 1)]
    assert cases(rows) == {"recent": (0, None), "spend_2": (2, TRIPLE), "hold_3": (3, None)}


def test_forced_action_replans_without_repeated_chip():
    report = dict(baseline=dict(chip=None), used=[],
                  alternatives=[dict(chip=TRIPLE, available=True, lineup=dict(chip=TRIPLE))])
    row = dict(reserve=0, plan=dict(gains=[{TRIPLE: 35}, {TRIPLE: 51}]))
    assert force(report, row, None)["plan"]["chips"] == [None, TRIPLE]
    assert force(report, row, TRIPLE)["plan"]["chips"] == [TRIPLE, None]
    with pytest.raises(ValueError):
        force(report, dict(row, reserve=1), TRIPLE)


def test_totals_and_starting_state_guard():
    base = [dict(round=n, start=dict(bank=1), held_boost="VER", chip=None,
                 end=dict(bank=2, free_transfers=3), lineup=dict(transfers=1, penalty=0),
                 event="Fixture", net=30, fix=None) for n in [1, 2, 3]]
    trial = deepcopy(base)
    trial[1].update(chip=TRIPLE, net=70)
    trial[2].update(net=-15)
    result = summarize(trial, base, 2)
    assert (result["immediate"], result["downstream"], result["delta"]) == (40, -45, -5)
    trial[1]["start"]["bank"] = 2
    with pytest.raises(ValueError, match="starting"):
        summarize(trial, base, 2)
