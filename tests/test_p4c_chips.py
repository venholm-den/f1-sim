import numpy as np

from scripts import p4c_chips as p
from src.fantasy_chip_calendar import opportunities, plan_calendar


def report(used=(), played=3, rounds_left=4, gains=None):
    gains = gains or dict(wildcard=20., limitless=30., triple_boost=15.)
    alts = [dict(chip=c, available=c not in used, gain=g, lineup=None) for c, g in gains.items()]
    alts.append(dict(chip="final_fix", available=False, gain=None, lineup=None))
    return dict(alternatives=alts, used=list(used), played=played, rounds_left=rounds_left)


def test_plan_from_matches_engine_planner():
    future = [dict(wildcard=25., final_fix=12.), dict(limitless=40., final_fix=12.), dict(triple_boost=10.)]
    for used in ((), ("final_fix",), ("wildcard", "limitless")):
        r = report(used=used)
        assert p.plan_from(r, opportunities(r), future) == plan_calendar(r, future)


def test_fix_rules():
    assert p.fix_rule("buffer", 12., 10) == 17.
    assert p.fix_rule("plain", 12., 10) == 12.
    assert p.fix_rule("decay", 12., 4) == 6.
    assert p.fix_rule("low5", 12., 10) == 5.
    assert p.fix_rule("never", 12., 10) is None and p.fix_rule("low5", None, 10) is None


def test_gain_sd_zero_without_noise_and_positive_with_it():
    week = dict(drivers=[dict(code=c, points=v) for c, v in zip("ABCDEF", (30, 20, 15, 10, 8, 5))],
                constructors=[dict(code=c, points=v) for c, v in zip("XYZ", (40, 20, 10))])
    base = dict(drivers=list("ABCDE"), constructors=list("XY"), boost="A", triple=None)
    alt = dict(base, drivers=list("ABCDF"), chip="wildcard")
    r = dict(baseline=base, alternatives=[dict(chip="wildcard", available=True, lineup=alt)])
    assert p.gain_sd(r, week, {})["wildcard"] == 0.
    dev = dict(F=np.arange(12.), E=np.zeros(12))
    assert p.gain_sd(r, week, dev)["wildcard"] > 0
