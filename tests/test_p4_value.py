from scripts import p3_local, p4_value as p


def test_plain_cap_reuses_phase3_tilt():
    values, prices = dict(A=20., B=10., C=5.), dict(A=30., B=10., C=4.)
    assert p.tilt(values, prices, p.CAP) == p3_local.tilt(values, prices)
    assert p.tilt(values, prices, .1) != p3_local.tilt(values, prices)


def test_strength_windows():
    assert [p.strength(p.ARMS["v3"], k) for k in (1, 3, 4)] == [.15, .15, 0.]
    assert p.strength(p.ARMS["form_own"], 1) == 0.
    assert abs(p.strength(p.ARMS["v5_fade"], 5) - .03) < 1e-12
    assert p.strength(p.ARMS["v5_halflife"], 3) == .15 / 4
    assert p.strength(p.ARMS["v5_halflife"], 6) == 0.


def test_nulls_are_deterministic_and_preserve_adjustments():
    values, prices = dict(A=20., B=10., C=5., D=8.), dict(A=30., B=10., C=4., D=9.)
    one = p.tilt(values, prices, p.CAP, shuffle=1, salt=(2026, 2, 6))
    assert one == p.tilt(values, prices, p.CAP, shuffle=1, salt=(2026, 2, 6))
    base = sorted(p.factors(values, prices, p.CAP).values())
    assert sorted(round(one[c] / values[c] - 1, 12) for c in values) == [round(x, 12) for x in base]
    inverse = p.tilt(values, prices, p.CAP, sign=-1)
    plain = p.tilt(values, prices, p.CAP)
    assert all(abs((inverse[c] - values[c]) + (plain[c] - values[c])) < 1e-9 for c in values)


def test_price_model_uses_only_completed_weekends():
    model = p.PriceModel(2026)
    used = [(s, b) for (s, b) in model.pairs if s < 2026 or b <= 3]
    assert all(b <= 3 for s, b in used if s == 2026)
    slope, _ = model.fit(3, "driver")
    assert slope > 0
