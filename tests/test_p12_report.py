import csv

import pytest

from scripts.p12_report import FIELDS, PRICES, YEARS, dataset, report


def ledger():
    for arm in ["recent", "tie", "pass", "loss"]:
        for year in YEARS:
            for price in PRICES:
                for shared in ([False, True] if year == 2026 else [False]):
                    for rnd in range(1, 24 if year == 2026 else 25):
                        total = 6101 if arm == "recent" else 6201
                        if arm == "tie" and shared and price == "archive":
                            total = 6200
                        if arm == "loss" and year == 2025 and price == "original":
                            total = 6100
                        row = dict.fromkeys(FIELDS, "")
                        row.update(arm=arm, year=year, scenario=price, common=str(shared),
                                   round=rnd, event=f"Test {rnd}", net=total if rnd == 1 else 0)
                        yield row


def test_strict_floor_and_earlier_season_gate():
    data = dataset(reversed(list(ledger())))
    assert [r["arm"] for r in data["ranks"] if r["passed"]] == ["pass"]
    assert data["ranks"][0]["aggregate"] == 18603
    assert data["paths"]["tie"]["2026_archive_shared"][0]["net"] == 6200


def test_incomplete_and_duplicate_rounds_fail():
    rows = list(ledger())
    with pytest.raises(ValueError):
        dataset(rows[:-1])
    with pytest.raises(ValueError):
        dataset(rows + rows[:1])


def test_report_embeds_data_safely(tmp_path):
    rows = list(ledger())
    for row in rows:
        row["event"] = "</script><script>alert(1)</script>"
    with (tmp_path / "verified.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    report(tmp_path)
    output = (tmp_path / "dashboard.html").read_text(encoding="utf8")
    assert "<script>alert(1)" not in output
    assert "2026_archive_shared" in output
