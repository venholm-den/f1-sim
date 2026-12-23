import json
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from scripts.p9_capture import build, save, digest, market


def fixture(root):
    event = dict(Season=2027, GamedayId=1, MeetingName="Synthetic GP", GDIsCurrent=1, GDStatus=1)
    schedule = [dict(event,SessionType=kind,SessionStartDateISO8601=when)
                for kind,when in [("Race","2027-03-14T15:00:00Z"),("Qualifying","2027-03-13T15:00:00Z")]]
    assets = [dict(PositionName="Driver" if n<23 else "Constructor", PlayerId=n, DriverTLA=f"D{n:02d}",
                   Value=5+n/2, IsActive=int(n!=22)) for n in range(34)]

    def fetch(url):
        return {"Data":{"Value":schedule if "schedule" in url else assets}}

    market.collect(root,years=[2027],official_only=True,now=datetime.fromisoformat("2027-03-13T13:00:00Z"),fetch=fetch)
    cm = next(market.archive_root(root).glob("captures/*/manifest.json"))
    summary = "Driver,avg_fantasy_points\n"+"".join(f"D{n:02d},{n/2}\n" for n in range(22))
    (root/"simulation_summary.csv").write_bytes(summary.encode())
    fm = root/"manifest.json"
    fm.write_text(json.dumps(dict(context=dict(year=2027,round=1,event="Synthetic GP",session="FP3",
        race_start_utc="2027-03-14T15:00:00Z",data_cutoff_utc="2027-03-13T13:10:00Z"),
        created_at_utc="2027-03-13T13:20:00Z",category="prospective",
        files={"simulation_summary.csv":digest(summary.encode())})))
    return dict(capture=cm,forecast=fm,lock="2027-03-13T14:45:00Z",drivers=22,constructors=11,demo=True)


def test_snapshot(tmp_path):
    record = build(**fixture(tmp_path))
    assert len(record["driver_points"])==22 and len(record["assets"])==34
    assert record["assets"][22]["is_active"] is False
    path = save(record,tmp_path)
    with pytest.raises(FileExistsError):
        save(dict(record,bundled_at="later"),tmp_path)
    assert json.loads(path.read_bytes())==record


@pytest.mark.parametrize("lock",["2027-03-13T13:20:00Z","2027-03-13T14:45:00","2027-03-13T15:01:00Z"])
def test_lock(tmp_path,lock):
    with pytest.raises(ValueError):
        build(**dict(fixture(tmp_path),lock=lock))


@pytest.mark.parametrize("key,value",[("round",2),("event","Wrong"),("session","Q"),("year",2026)])
def test_origin(tmp_path,key,value):
    inputs = fixture(tmp_path)
    fm = inputs["forecast"]
    m = json.loads(fm.read_bytes())
    m["context"][key]=value
    fm.write_text(json.dumps(m))
    with pytest.raises(ValueError):
        build(**inputs)


def test_coverage_and_integrity(tmp_path):
    inputs = fixture(tmp_path)
    with pytest.raises(ValueError,match="market size"):
        build(**dict(inputs,drivers=21))
    (tmp_path/"simulation_summary.csv").write_text("invalid")
    with pytest.raises(ValueError,match="Checksum"):
        build(**inputs)


if __name__=="__main__":
    with TemporaryDirectory() as tmp:
        print(save(build(**fixture(Path(tmp))),Path("outputs/phase9/demo")))


def test_refresh_uses_new_capture_and_fails_closed(tmp_path, monkeypatch):
    from scripts.p9_capture import refresh
    params = fixture(tmp_path)
    folder = params.pop("capture").parent
    params.pop("demo")
    root = market.archive_root(tmp_path)
    raw = json.loads((folder / "raw.json").read_bytes())
    schedule = json.loads((root / "schedules" / "2027.json").read_bytes())
    now = datetime.fromisoformat("2027-03-13T14:00:00Z")
    monkeypatch.setattr(market, "utc_now", lambda:now)
    def fetch(url):
        return schedule if "schedule" in url else raw
    result = refresh(tmp_path, **params, fetch=fetch)
    assert result["market_at"] == now.isoformat()
    assert len(result["driver_points"]) == 22
    with pytest.raises(ValueError,match="No fresh"):
        refresh(tmp_path, **params, fetch=lambda _: {})
    with pytest.raises(ValueError,match="window"):
        refresh(tmp_path, **dict(params,lock=now.isoformat()), fetch=fetch)
