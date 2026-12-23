"""Offline test of Final Fix reserves on the adaptive opening strategy."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

import pandas as pd

from scripts.audit_fantasy_2026 import audit
from scripts.dynamic_sensitivity import ADAPTIVE, PIN
from scripts.hybrid_dynamic import replay as season_replay, u

BASE = Path("outputs/dynamic_sensitivity/r1/replay.json")
CHECKSUM = "1f3b601dde27931e90cf318d732f53ce77c0c6982ea0c32dbe8d72efbc67dead"
POLICIES = ("fix_control", "fix_half", "fix_decay", "fix_buffer", "fix_cautious", "fix_pass")


def threshold(policy, hurdle, rounds_left):
    """Change only the post-qualifying exercise rule. Leave pre-lock planning intact."""
    if hurdle is None or policy == "fix_pass":
        return None
    return {
        "fix_control": hurdle,
        "fix_half": hurdle / 2,
        "fix_decay": hurdle * min(1, (rounds_left - 1) / 6),
        "fix_buffer": hurdle + 5,
        "fix_cautious": hurdle + 10,
    }[policy]


def replay(year):
    return season_replay(year, archive=ADAPTIVE, planners=dict.fromkeys(POLICIES),
                         fix_threshold=threshold)


def run(output):
    if u.digest(BASE) != CHECKSUM or u.digest(ADAPTIVE / "forecasts.json") != PIN:
        raise ValueError("Archive drift")
    with ProcessPoolExecutor(3) as pool:
        rows = [r for season in pool.map(replay, (2026, 2025, 2024)) for r in season]
    archived = {(r["year"], r["round"]): r for r in json.loads(BASE.read_bytes())["decisions"]
                if r["policy"] == "adaptive_opening_3"}
    for r in rows:
        if r["policy"] == "fix_control":
            old = archived[r["year"], r["round"]]
            if any(old[k] != r[k] for k in old if k != "policy"):
                raise ValueError("Failed to reproduce benchmark")
    frame = pd.DataFrame(rows)
    scores = frame.pivot(index=["year", "round", "event"], columns="policy", values="net")
    if (scores.shape != (71, len(POLICIES)) or scores.isna().any().any()
            or frame.dropna(subset=["chip"]).duplicated(["policy", "year", "chip"]).any()):
        raise ValueError("Incomplete seasons or duplicate chip")
    ledger = [dict(policy=p, **entry) for p in POLICIES for entry in
              audit([r for r in rows if r["year"] == 2026 and r["policy"] == p])]
    annual = scores.groupby(level="year").sum().T
    annual["total"] = annual.sum(axis=1)
    print(annual)
    output.mkdir(parents=True, exist_ok=False)
    annual.to_csv(output / "annual.csv")
    pd.DataFrame(ledger).to_csv(output / "ledger.csv", index=False)
    hashes = {str(p):u.digest(p) for p in (BASE, ADAPTIVE / "forecasts.json", Path(__file__))}
    (output / "replay.json").write_text(json.dumps(dict(activated=False, hashes=hashes,
        decisions=rows), allow_nan=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output)
