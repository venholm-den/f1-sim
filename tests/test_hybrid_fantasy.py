import pytest
from scripts.hybrid_fantasy import observe, weight, projections, unified


def test_blend_shrinks_and_clips():
    origin = (2026, 1)
    assert weight([], origin) == .5
    assert weight([((2025, 1), 0, 0)], origin) == .5
    d, x = observe([dict(direct=10, form=0, actual=10), dict(direct=5, form=5, actual=2)])
    assert d == x == 50
    assert weight([((2025, 1), d, x)], origin) == pytest.approx(4/7)
    assert weight([((2025, 1), 1, -99)], origin) == 0
    assert weight([((2025, 1), 1, 99)], origin) == 1


@pytest.mark.parametrize('last', [(2026, 1), (2026, 2)])
def test_rejects_current_or_future_label(last):
    with pytest.raises(ValueError, match='before'):
        weight([(last, 1, 1)], (2026, 1))


def test_format_and_timing_are_isolated(monkeypatch):
    import scripts.hybrid_fantasy as module
    monkeypatch.setattr(module, 'YEARS', [2026])
    events = [dict(roundNumber=n, name=str(n), sprint=n == 3) for n in range(1, 5)]
    archive = {(2026, n):dict(year=2026, round=n, event=str(n), format='Sprint' if n==3 else 'Standard',
                              timing='stage_only' if n==2 else 'timed', direct={}) for n in range(1, 5)}
    monkeypatch.setattr(unified, 'archive', lambda _: (archive, {'2025':0, '2026':0}))
    def market(_, year):
        rows = {n:[dict(season=year, round=n, code=c, asset_id=c, asset_type=k, price=10)
                   for c,k in [('A','driver'),('B','constructor')]] for n in range(1,5)}
        return {'races':events}, rows if year==2026 else {}, 0
    monkeypatch.setattr(unified, 'read_market', market)
    monkeypatch.setattr(unified, 'active', lambda rows:rows)
    monkeypatch.setattr(unified, 'outcomes', lambda *args: {'A':dict(actual_points=10), 'B':dict(actual_points=0)})
    def week(points):
        return dict(drivers=[dict(code='A',points=points)], constructors=[dict(code='B',points=points)])
    monkeypatch.setattr(unified, 'estimates', lambda *args, **kwargs: {'direct':[week(10)]})
    monkeypatch.setattr(unified, 'form', lambda *args: [week(0)])
    adapter, _, rows = projections(None)
    assert rows.prior_count.tolist() == [0,0,0,0,1,1]
    assert rows.hybrid.tolist() == pytest.approx([5,5,5,5,40/7,30/7])
    assert 'direct' not in adapter[1]
    assert adapter[3]['direct']['drivers'][0]['points'] == pytest.approx(40/7)
