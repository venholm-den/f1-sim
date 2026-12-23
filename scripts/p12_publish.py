"""Revalidate the three Phase 12 experiments and publish one local comparison."""
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from scripts import p11_audit, p12_fantasy, p12_report, p12_rolling, p12_chips

ROOT = Path("outputs/phase12")


def combine(root=ROOT):
    control = None
    frames = []
    for name, module in (("r1", p12_fantasy), ("rolling", p12_rolling), ("chips", p12_chips)):
        folder = root / name
        p12_fantasy.audit(folder)
        frame = pd.read_csv(folder / "verified.csv", keep_default_na=False)
        p11_audit.check_coverage(frame, module.POLICIES)
        if control is None:
            control = frame[frame.arm == "recent"]
            frames.append(control)
        else:
            p11_audit.check_control(frame, control)
        frames.append(frame[frame.arm != "recent"])
    merged = pd.concat(frames, ignore_index=True)
    arms = merged.arm.unique()
    p11_audit.check_coverage(merged, arms)
    with patch.object(p11_audit, "TARGET", 6201):
        scores = p11_audit.summarize(merged)
    output = root / "comparison"
    output.mkdir(exist_ok=True)
    merged.to_csv(output / "verified.csv", index=False)
    scores.to_csv(output / "leaderboard.csv")
    p12_report.report(output)
    print(len(merged), "distinct decisions across", len(arms), "strategies")


if __name__ == "__main__":
    combine()
