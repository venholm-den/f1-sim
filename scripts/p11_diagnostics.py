"""Separate field-average calibration from driver variation on the matched cohort."""
from pathlib import Path

import pandas as pd


def decompose(rows):
    """Exact Brier identity. Means use the scored drivers, for attribution only."""
    if rows.empty or rows.code.duplicated().any() or rows.manifest.nunique() != 1:
        raise ValueError("Expected one matched snapshot")
    result = {"n": len(rows)}
    for model in ("simulator", "candidate"):
        forecast = rows[model]
        actual = rows.outcome
        if not forecast.between(0, 1).all() or not actual.isin([0, 1]).all():
            raise ValueError("Invalid probability or outcome")
        result[model] = ((forecast - actual) ** 2).mean()
        result[model + "_flat"] = ((forecast.mean() - actual) ** 2).mean()
    gain = result["simulator"] - result["candidate"]
    level = result["simulator_flat"] - result["candidate_flat"]
    return dict(result, gain=gain, level=level, driver=gain - level)


def run(folder):
    ledger = pd.read_csv(folder / "drivers.csv")
    records = []
    for (year, rnd), group in ledger[ledger.last_prelock].groupby(["year", "round"]):
        records.append(dict(year=year, round=rnd, **decompose(group)))
    result = pd.DataFrame(records)
    result.to_csv(folder / "attribution.csv", index=False)
    print(result.mean().to_string())
    print("Leave-one-weekend-out range")
    for key in ["gain", "level", "driver"]:
        rest = (result[key].sum() - result[key]) / (len(result) - 1)
        print(key, rest.min(), rest.max())


if __name__ == "__main__":
    run(Path("outputs/phase11/retirement"))
