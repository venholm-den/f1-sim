"""Independent Fantasy legality, pricing, scoring and Phase 9 control checks."""
import argparse
import json
from math import isfinite
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from scripts import phase9, phase9_report
from scripts.p10_report import LEDGER, PIN

KEY = ["year", "scenario", "common", "round"]
TARGET = 6200


def check_control(frame, reference):
    def recent(rows):
        return rows.loc[rows.arm == "recent"].set_index(KEY, verify_integrity=True).sort_index()

    try:
        pd.testing.assert_frame_equal(recent(frame), recent(reference), check_exact=True,
                                      check_dtype=False, check_like=True)
    except AssertionError as exc:
        raise ValueError("Phase 9 recent control drift") from exc


def check_coverage(frame, arms):
    expected = {(arm, year, scenario, common, rnd)
                for arm in arms for year in (2024, 2025, 2026)
                for scenario in phase9.MODES for common in ([False, True] if year == 2026 else [False])
                for rnd in range(1, 24 if year == 2026 else 25)}
    columns = ["arm", *KEY]
    if (not set(columns + ["net"]).issubset(frame.columns)
            or len(frame) != len(expected)
            or set(frame[columns].itertuples(index=False, name=None)) != expected
            or not frame.net.map(isfinite).all()):
        raise ValueError("Incomplete Fantasy ledger")


def summarize(frame):
    totals = frame.groupby(["arm", "year", "scenario", "common"]).net.sum().unstack(
        ["year", "scenario", "common"])
    scores = pd.DataFrame(index=totals.index)
    for (year, mode, common), values in totals.items():
        key = f"{year}_{mode}" + ("_shared" if common else "")
        scores[key] = values
        scores[key + "_delta"] = values - values.loc["recent"]
    prior = totals.loc[:, totals.columns.get_level_values("year") < 2026]
    scores["prior_ok"] = prior.ge(prior.loc["recent"], axis="columns").all(axis=1)
    scores["worst"] = totals[2026].min(axis=1)
    scores["min_total"] = sum(totals[year].xs(False, level="common", axis=1)
                              for year in (2024, 2025, 2026)).min(axis=1)
    scores["pass_all"] = scores.prior_ok & (scores.worst >= TARGET)
    return scores.sort_values(["pass_all", "worst", "min_total"], ascending=False, kind="stable")


def report(folder):
    protocol = json.loads((folder / "protocol.json").read_bytes())
    replay = json.loads((folder / "replay.json").read_bytes())
    rows = replay.pop("decisions")
    common = json.loads((folder / "common.json").read_bytes())
    digest = phase9.engine.u.digest
    if (protocol != replay or protocol["activated"] is not False or "recent" not in protocol["arms"]
            or protocol["scenarios"] != list(phase9.MODES) or not protocol["hashes"]
            or any(digest(Path(k)) != v for k, v in protocol["hashes"].items())
            or digest(LEDGER) != PIN):
        raise ValueError("Input or protocol drift")
    if ([r for r in common if r["round"] < 19] !=
            [r for r in rows if r["year"] == 2026 and r["round"] < 19]):
        raise ValueError("Shared-roster paths differ before round 19")
    with patch.object(phase9, "ARMS", protocol["arms"]):
        frame = pd.concat([phase9_report.verify(rows), phase9_report.verify(common, True)],
                          ignore_index=True)
    check_coverage(frame, protocol["arms"])
    check_control(frame, pd.read_csv(LEDGER, keep_default_na=False))
    scores = summarize(frame)
    frame.to_csv(folder / "verified.csv", index=False)
    scores.to_csv(folder / "leaderboard.csv")
    print(len(frame), "verified decisions")
    print(scores[["prior_ok", "worst", "min_total", "pass_all"]].to_string())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    report(parser.parse_args().folder)
