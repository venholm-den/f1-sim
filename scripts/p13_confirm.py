"""Independent sequential rerun. Carry every boost through the next planner call."""
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from scripts import phase9, p13_reserve, p12_fantasy

ROOT = Path("outputs/phase13")
POLICIES = p13_reserve.POLICIES


def season(year, common=False, *, policies, adjust):
    original = phase9.engine.replay

    def replay(season_year, *, chooser, **kwargs):
        def choose(name, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner):
            report, row = chooser(name, state, boost, quote, prior, events, rnd, last, models,
                                  reference, rules, planner=planner)
            if name.endswith("__spendable") and models is None:
                # Only the planned chip slot determines eligibility, never eventual results.
                if not row["plan"]["chips"][0] and not row["lineup"]["chip"]:
                    chosen = row["lineup"]["boost"]
                    if boost in row["lineup"]["drivers"] and boost != chosen:
                        values = {a["code"]: a["points"] for a in row["projection"]["drivers"]}
                        if values[chosen] - values[boost] < 10:
                            team = dict(row["lineup"], boost=boost)
                            report["baseline"] = team
                            row["lineup"] = team
            return report, row
        return original(season_year, chooser=choose, **kwargs)

    with patch.object(phase9.engine, "replay", replay):
        return p13_reserve.season(year, common, policies=policies, adjust=adjust)


def run():
    output = ROOT / "confirmation"
    pins = {path: phase9.engine.u.digest(path) for path in
            (Path(__file__), Path(phase9.__file__), Path(p13_reserve.__file__), Path(p13_reserve.p13_policy.__file__),
             Path(p13_reserve.p13_retention.__file__), p13_reserve.p13_policy.EXTRA)}
    with patch.object(phase9, "season", season):
        phase9.run(output, policies=POLICIES, extra_pins=pins)
    p12_fantasy.audit(output)
    def ledger(folder, arm):
        rows = pd.read_csv(folder / "verified.csv", keep_default_na=False)
        return rows[rows.arm == arm].drop(columns=["arm","policy"]).reset_index(drop=True)
    pd.testing.assert_frame_equal(ledger(output,"spendable"), ledger(ROOT/"persistence","persistent"),
                                  check_exact=True)
    print("All 282 winner decisions reproduced with sequential boost carry")


if __name__ == "__main__":
    run()
