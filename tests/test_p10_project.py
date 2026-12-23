from datetime import datetime
import json

import pytest

from scripts.p10_project import market, project
from scripts.p10_capture import build, save
from tests.test_p10_capture import fixture


def history(root):
    race = dict(Season=2027,GamedayId=1,MeetingName="Earlier GP",GDIsCurrent=1,GDStatus=4,
                SessionType="Race",SessionStartDateISO8601="2027-03-14T15:00:00Z")
    assets = [dict(PositionName="Driver" if n<23 else "Constructor",PlayerId=n,DriverTLA=f"D{n:02d}",
                   Value=5+n/2,IsActive=int(n!=22),GamedayPoints=24,SprintPoints=4) for n in range(34)]
    def fetch(url):
        schedule = [race,dict(race, SessionType="Sprint", SessionStartDateISO8601="2027-03-13T15:00:00Z")]
        return {"Data":{"Value":schedule if "schedule" in url else assets}}
    market.collect(root,years=[2027],official_only=True,now=datetime.fromisoformat("2027-03-14T20:00:00Z"),fetch=fetch)
    return next(market.archive_root(root).glob("captures/*/manifest.json"))


def inputs(root, monkeypatch):
    args = fixture(root,True)
    args.pop("forecast")
    args.pop("demo")
    monkeypatch.setattr(market,"utc_now",lambda:datetime.fromisoformat("2027-03-20T13:50:00Z"))
    return args


@pytest.mark.parametrize("with_history",[False, True])
def test_forecast_to_snapshot(tmp_path,monkeypatch,with_history):
    args = inputs(tmp_path,monkeypatch)
    prior = [history(tmp_path/"prior")] if with_history else []
    path = project(**args,history=prior,folder=tmp_path/"out")
    record = build(**args,forecast=path)
    assert len(record["driver_points"])==22 and len(record["constructor_points"])==11
    regular = (20+17)/2 if with_history else 17
    sprint = (4+regular*.25)/2 if with_history else 17*.25
    assert record["constructor_points"]["D24"] == regular+sprint
    assert record["sprint_constructor_points"]["D24"] == sprint
    assert save(record,tmp_path/"sealed").is_file()
    with pytest.raises(FileExistsError):
        project(**args,history=prior,folder=tmp_path/"out")


@pytest.mark.parametrize("case",["duplicate","tamper","future","unsettled","lock"])
def test_rejections(tmp_path,monkeypatch,case):
    args = inputs(tmp_path,monkeypatch)
    old = history(tmp_path/"prior")
    paths = [old]
    if case=="duplicate":
        paths.append(old)
    elif case=="tamper":
        (old.parent/"raw.json").write_bytes(b"{}")
    elif case=="future":
        m = json.loads(old.read_bytes())
        m["requested_at"]="2027-03-15T10:00:00Z"
        m["received_at"]="2027-03-15T10:00:00Z"
        old.write_text(json.dumps(m))
    elif case=="unsettled":
        paths = [args["capture"]]
    else:
        args["lock"]="2027-03-20T13:50:00Z"
    with pytest.raises(ValueError):
        project(**args,history=paths,folder=tmp_path/"out")
    assert not (tmp_path/"out").exists()


def test_regular_weekend(tmp_path,monkeypatch):
    args = fixture(tmp_path,False)
    args.pop("demo")
    args.pop("forecast")
    monkeypatch.setattr(market,"utc_now",lambda:datetime.fromisoformat("2027-03-13T13:50:00Z"))
    path = project(**args,history=[],folder=tmp_path/"out")
    record = build(**args,forecast=path)
    assert record["constructor_points"]["D24"] == 17
    assert not record["sprint_constructor_points"]
