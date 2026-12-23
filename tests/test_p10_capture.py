import json
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from scripts.p10_capture import build, save, digest, market, projections


def fixture(root, sprint):
    number = 2 if sprint else 1
    day = 20 if sprint else 13
    event = dict(Season=2027, GamedayId=number, MeetingName="Synthetic GP", GDIsCurrent=1, GDStatus=1)
    race = f"2027-03-{day+1}T15:00:00Z"
    schedule = [dict(event, SessionType=kind, SessionStartDateISO8601=when)
                for kind,when in [("Race",race),("Qualifying",f"2027-03-{day}T17:00:00Z")]]
    if sprint:
        schedule.append(dict(event, SessionType="Sprint", SessionStartDateISO8601=f"2027-03-{day}T15:00:00Z"))
    assets = [dict(PositionName="Driver" if n<23 else "Constructor", PlayerId=n, DriverTLA=f"D{n:02d}",
                   Value=5+n/2, IsActive=int(n!=22)) for n in range(34)]

    def fetch(url):
        return {"Data":{"Value":schedule if "schedule" in url else assets}}

    market.collect(root,years=[2027],official_only=True,
                   now=datetime.fromisoformat(f"2027-03-{day}T13:00:00Z"),fetch=fetch)
    cm = next(market.archive_root(root).glob("captures/*/manifest.json"))
    content = "asset_type,code,regular_points,sprint_points\n"
    for i,a in enumerate(assets):
        if a["IsActive"]:
            extra = i/4 if sprint else ""
            content += f"{a['PositionName'].lower()},{a['DriverTLA']},{i/2},{extra}\n"
    (root/"fantasy_projection.csv").write_bytes(content.encode())
    fm = root/"manifest.json"
    ctx = dict(year=2027, round=number, event="Synthetic GP", session="FP1" if sprint else "FP3",
               sprint=sprint,race_start_utc=race,data_cutoff_utc=f"2027-03-{day}T13:10:00Z")
    fm.write_text(json.dumps(dict(context=ctx,created_at_utc=f"2027-03-{day}T13:20:00Z",
                  category="prospective",files={"fantasy_projection.csv":digest(content.encode())})))
    return dict(capture=cm, forecast=fm, lock=f"2027-03-{day}T14:45:00Z", drivers=22, constructors=11, demo=True)


@pytest.mark.parametrize("sprint",[True,False])
def test_both(tmp_path,sprint):
    record = build(**fixture(tmp_path,sprint))
    assert len(record["driver_points"]) == 22
    assert len(record["constructor_points"]) == 11
    assert record["constructor_points"]["D24"] == (18 if sprint else 12)
    assert record["sprint_driver_points"].get("D12") == (3 if sprint else None)
    save(record,tmp_path)
    with pytest.raises(FileExistsError):
        save(record,tmp_path)


@pytest.mark.parametrize("bad",["sha","late","format","live","stage","count"])
def test_guard(tmp_path,monkeypatch,bad):
    params = fixture(tmp_path,True)
    f = params["forecast"]
    m = json.loads(f.read_bytes())
    if bad=="sha":
        (tmp_path/"fantasy_projection.csv").write_text("changed")
    if bad=="late":
        params["lock"] = m["created_at_utc"]
    if bad=="format":
        m["context"]["sprint"] = False
    if bad=="stage":
        m["context"]["session"] = "Q"
    if bad=="count":
        params["drivers"] = 21
    if bad=="live":
        params["demo"] = False
        monkeypatch.setattr(market,"utc_now",lambda:datetime.fromisoformat(params["lock"]))
    f.write_text(json.dumps(m))
    with pytest.raises(ValueError):
        build(**params)


@pytest.mark.parametrize("row",["","driver,A,1,","driver,A,nan,2","driver,B,1,1","driver,A,1,2\ndriver,A,2,2"])
def test_missing_and_invalid(row):
    with pytest.raises(ValueError):
        projections(("asset_type,code,regular_points,sprint_points\n"+row).encode(),{"driver":{"A"},"constructor":set()},True)


if __name__=="__main__":
    for sprint in (False,True):
        with TemporaryDirectory() as folder:
            print(save(build(**fixture(Path(folder),sprint)),Path("outputs/phase10/demo")))
