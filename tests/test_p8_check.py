import pytest

from scripts.p8_check import validate


def fixture():
    ds, cs = list("ABCDE"), list("XY")
    event = dict(name="GP", roundNumber=1)
    field = dict(drivers=[dict(abbreviation=c, isActive=True, price=10) for c in "ABCDEF"],
                 constructors=[dict(abbreviation=c) for c in cs])
    result = dict(season=2026, raceResults={"1": field, "2": field})
    times = dict(qualifying="2026-08-01T12:00:00Z", race="2026-08-02T12:00:00Z")
    raw = dict(seasonResult=result, races=[event, dict(name="Next", roundNumber=2,
                                                       start_times=times, sprint=False)])
    start = dict(current=[], bank=0., used=[], free_transfers=2, played=0, rounds_left=2)
    carried = dict(start, current=ds+cs, bank=30., played=1, rounds_left=1)
    team = dict(drivers=ds, constructors=cs, boost="A", triple=None, transfers=0, transfers_in=[],
                transfers_out=[], penalty=0, cost=70., budget=100., restores=False, chip=None,
                next_bank=30., next_free=2)
    first = dict(year=2026, round=1, event="GP", policy="policy", chip=None, held_boost=None,
                 fix=None, start=start, end=carried, lineup=team,
                 plan=dict(chips=[None, "final_fix"], recommended=None))
    fix = dict(outgoing="A", incoming="F", boost="F", chip="final_fix", price_delta=0)
    second = dict(first, round=2, event="Next", chip="final_fix", held_boost="A", fix=fix,
                  start=carried.copy(), end=dict(carried, played=2, rounds_left=0,
                                                used=["final_fix"], free_transfers=3),
                  plan=dict(chips=["final_fix"], recommended=None), lineup=dict(team, next_free=3))
    return [first, second], raw


def test_complete_path_and_transferred_boost():
    rows, raw = fixture()
    validate(rows, raw)
    rows[1]["fix"]["boost"] = "A"
    with pytest.raises(ValueError, match="Final Fix"):
        validate(rows, raw)


@pytest.mark.parametrize("field,key,value,message", [
    ("start", "bank", 1., "carry"),
    ("lineup", "triple", "A", "multipliers"),
    ("lineup", "transfers_in", ["F"], "transfers"),
    ("plan", "chips", ["limitless", "limitless"], "chip calendar"),
    ("end", "used", [], "closing state"),
    ("fix", "price_delta", 1., "Final Fix"),
])
def test_reject_mutation(field, key, value, message):
    rows, raw = fixture()
    rows[-1][field][key] = value
    with pytest.raises(ValueError, match=message):
        validate(rows, raw)


def test_reject_late_qualifying():
    rows, raw = fixture()
    raw["races"][1]["start_times"]["qualifying"] = "2026-08-02T10:00:00Z"
    with pytest.raises(ValueError, match="Final Fix"):
        validate(rows, raw)
