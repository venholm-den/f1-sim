import json
from datetime import timedelta
from pathlib import Path

import pytest

from scripts import p10_track as track
from scripts.p9_capture import save


def completed(folder, f, *, missing=False, status=4, demo=True):
    race = track.stamp(f["race"])
    sessions = [dict(Season=f["season"], GamedayId=f["round"], MeetingName=f["event"],
                     GDIsCurrent=1, GDStatus=status, SessionType=kind,
                     SessionStartDateISO8601=start.isoformat())
                for kind,start in [("Race",race),("Sprint" if f["sprint"] else "Qualifying",track.stamp(f["lock"]))]]
    assets = [dict(PositionName=a["asset_type"].title(), PlayerId=a["asset_id"], DriverTLA=a["code"],
                   Value=a["price"], IsActive=int(a["is_active"]), GamedayPoints=i%11-1,
                   SprintPoints=None if missing else i%4) for i,a in enumerate(f["assets"])]

    def fetch(url):
        return {"Data":{"Value":sessions if "schedule" in url else assets}}

    market = track.market
    result = market.collect(folder, years=[f["season"]], official_only=True, force=True,
                            now=race+timedelta(hours=6), fetch=fetch)
    assert result["status"] == "updated", result
    path = next(market.archive_root(folder).glob(f"captures/*_official_{f['season']}_{f['round']}_*/manifest.json"))
    if demo:
        manifest = json.loads(path.read_bytes())
        manifest["synthetic"] = True
        path.write_text(json.dumps(manifest))
    return path


def fixture(folder, sprint=True, demo=True, **kwargs):
    from tests.test_p9_capture import fixture as inputs
    from scripts.p9_capture import build
    f = build(**inputs(folder/"inputs"))
    f.update(schema=2, stage='FP1' if sprint else 'FP3', sprint=sprint, synthetic=demo, constructor_points={f"D{i}":i for i in range(23,34)},
             bundled_at="2027-03-13T13:45:00Z")
    for kind in ("constructor","driver"):
        f["sprint_"+kind+"_points"] = {k:1 for k in f[kind+"_points"]} if sprint else {}
    return save(f,folder), completed(folder/"outcomes",f,demo=demo,**kwargs)


@pytest.mark.parametrize("sprint,count",[(False,33),(True,66)])
def test_metrics(tmp_path,sprint,count):
    pair = fixture(tmp_path,sprint)
    assert track.run([pair],tmp_path/"scored",True)==count
    rows = track.score(*pair,True)
    assert rows[0]["error"] == 1
    assert len(list(track.aggregate(rows,["market","scope"]))) == (4 if sprint else 2)
    refs, = json.loads((tmp_path/"scored"/"pairs.json").read_bytes())
    for field, path in zip(("snapshot","result"),pair):
        assert (tmp_path/"scored"/refs[field]).resolve() == path.resolve()
    with pytest.raises(ValueError,match="Duplicate"):
        track.run([pair,pair],tmp_path/"duplicate",True)
    with pytest.raises(ValueError,match="identity"):
        track.score(*pair)


@pytest.mark.parametrize("options", [dict(status=3), dict(missing=True)])
def test_incomplete(tmp_path,options):
    with pytest.raises(ValueError):
        track.score(*fixture(tmp_path,**options),True)


def test_live_clocks(tmp_path,monkeypatch):
    pair = fixture(tmp_path,demo=False)
    monkeypatch.setattr(track.market,"utc_now",lambda:track.stamp("2027-03-15T00:00:00Z"))
    assert len(track.score(*pair))==66
    payload=json.loads(pair[0].read_bytes())
    payload["bundled_at"]=payload["lock"]
    pair[0].write_text(json.dumps(payload))
    with pytest.raises(ValueError,match="Late"):
        track.score(*pair)


def test_integrity(tmp_path):
    snapshot, path = fixture(tmp_path)
    (path.parent/"raw.json").write_text("{}")
    with pytest.raises(ValueError,match="Checksum"):
        track.score(snapshot,path,True)


def test_wrong_event_and_wrong_asset(tmp_path):
    snapshot, path = fixture(tmp_path)
    f = json.loads(snapshot.read_bytes())
    replacement = save(dict(f, event="Different GP"),tmp_path)
    with pytest.raises(ValueError,match="Event"):
        track.score(replacement,path,True)
    f["assets"][0]["asset_id"] = "unmatched"
    with pytest.raises(ValueError,match="Unmatched"):
        track.score(save(f,tmp_path),path,True)


def test_pre_race_results_rejected(tmp_path):
    snapshot, path = fixture(tmp_path)
    m = json.loads(path.read_bytes())
    m["requested_at"] = json.loads(snapshot.read_bytes())["lock"]
    path.write_text(json.dumps(m))
    with pytest.raises(ValueError,match="clocks"):
        track.score(snapshot,path,True)


if __name__=="__main__":
    out = Path("outputs/phase10/tracking")
    snapshots = sorted(Path("outputs/phase10/demo").glob("demo-*.json"))
    assert len(snapshots)==2
    pairs = [(s,completed(out/"fixtures",json.loads(s.read_bytes()))) for s in snapshots]
    print(track.run(pairs,out/"report",True))

