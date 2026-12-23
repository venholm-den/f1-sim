import numpy as np

from scripts import p4b_decision as p


def week():
    drivers = [dict(code=c, price=pr, points=pt) for c, pr, pt in
               (("A", 30., 30.), ("B", 20., 22.), ("C", 10., 12.), ("D", 8., 9.), ("E", 6., 6.), ("F", 5., 4.))]
    cons = [dict(code=c, price=pr, points=pt) for c, pr, pt in (("X", 30., 40.), ("Y", 10., 15.), ("Z", 8., 9.))]
    return dict(drivers=drivers, constructors=cons)


def test_downside_penalises_only_negative_deviations():
    dev = dict(A=np.array([-10., 10.]), B=np.array([5., 5.]))
    out = p.downside(week(), dev)
    pts = {a["code"]: a["points"] for a in out["drivers"]}
    assert pts["B"] == 22. and abs(pts["A"] - (30. - p.DOWNSIDE * np.sqrt(50.))) < 1e-9


def test_eb_shrink_moves_noisy_assets_towards_median():
    dev = dict(A=np.array([-30., 30.]), C=np.array([0., 0.]))
    out = p.eb_shrink(week(), dev)
    pts = {a["code"]: a["points"] for a in out["drivers"]}
    m = np.median([30., 22., 12., 9., 6., 4.])
    assert abs(pts["A"] - m) < abs(30. - m) and pts["C"] == 12.


def test_permute_keeps_values_and_is_seeded():
    one, two = p.permute(week(), 1, (2026, 3)), p.permute(week(), 1, (2026, 3))
    assert one == two
    assert sorted(a["points"] for a in one["drivers"]) == sorted(a["points"] for a in week()["drivers"])


def test_boost_rule_respects_lineup_and_updates_expectation():
    lineup = dict(drivers=["A", "B", "C", "D", "E"], boost="A", expected_net=100.)
    dev = dict(A=np.array([-40., -40., 10.]), B=np.array([0., 0., 0.]))
    out = p.apply_boost("q25", week(), lineup, dev)
    assert out["boost"] == "B" and out["expected_net"] == 92.
    assert p.apply_boost("median", week(), lineup, dict())["boost"] == "A"


def test_transfer_margin_keeps_free_moves():
    state = dict(current=["A", "B", "C", "D", "E", "X", "Y"], bank=0., free_transfers=2)
    lineup = dict(transfers=1, expected_net=1.)
    assert p.apply_transfers("margin", week(), state, lineup) is lineup
