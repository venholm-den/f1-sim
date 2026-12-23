from datetime import datetime, timedelta, timezone

from scripts.p8_prices import exits, quotes


def test_exact_prelock_only():
    start = datetime(2026, 11, 7, 18, tzinfo=timezone.utc)
    proxy = start - timedelta(minutes=15)
    event = dict(name="Brazil", sprint=True, start_times=dict(
        race=start.isoformat(), sprint=start.isoformat(), qualifying=(start+timedelta(hours=4)).isoformat()))
    row = dict(event="Brazil", race_start=start.isoformat(), points_status="unavailable")
    before = proxy - timedelta(minutes=2)
    ok = (before, "main", "hash", row)
    records = [ok, (proxy,"main","hash",row), (before,"main","hash",dict(row,event="China")),
               (before,"main","hash",dict(row,points_status="completed"))]
    assert quotes(records,event) == (proxy,[ok])


def test_join_by_seat_not_code():
    asset = dict(asset_id="FER_BEA", asset_type="driver", code="BEA", is_active="true")
    old = dict(asset,is_active="false")
    other = dict(old,asset_id="HAA_BEA")
    assert list(exits([asset],[old,other])) == [(asset,old)]
