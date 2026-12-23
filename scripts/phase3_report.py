"""Join both registered panels and measure roster changes and forecast error."""
import argparse
import json
from pathlib import Path
from statistics import mean

import pandas as pd

from scripts import audit57, p3_local, phase3, p3_projection
from scripts.audit_fantasy_2026 import archive


def decision_key(row):
    team = row["lineup"]
    fix = row["fix"] or {}
    return (tuple(sorted(team["drivers"])), tuple(sorted(team["constructors"])),
            team["boost"], team["triple"], row["chip"], fix.get("incoming"), fix.get("outgoing"))


def errors(row, market):
    result = {}
    for kind in ("drivers", "constructors"):
        settled = {a["abbreviation"]: a for a in market[kind] if kind == "constructors" or a["isActive"]}
        predicted = row["projection"][kind]
        if len(predicted) != len(settled) or {a["code"] for a in predicted} != settled.keys():
            raise ValueError("Incomplete paired field")
        if any(a["price"] != settled[a["code"]]["price"] for a in predicted):
            raise ValueError("Price differs from audit archive")
        result[kind] = mean(abs(a["points"] - settled[a["code"]]["totalPoints"]) for a in predicted)
    return result


def summary(path, form):
    diffs = []
    changed = []
    timing = {}
    for r, base in zip(path, form, strict=True):
        if audit57.key(r) != audit57.key(base):
            raise ValueError("Round mismatch")
        diff = r["net"] - base["net"]
        diffs.append(diff)
        timing[r["timing"]] = timing.get(r["timing"], 0) + diff
        if decision_key(r) != decision_key(base):
            changed.append(r["round"])
    return dict(wins=sum(d > 0 for d in diffs), losses=sum(d < 0 for d in diffs),
                first_change=changed[0] if changed else None, changed=len(changed),
                delta_excluding_best=sum(diffs) - max(diffs),
                timed_delta=timing.get("timed", 0), other_delta=sum(diffs)-timing.get("timed", 0),
                fees=sum(r["lineup"]["penalty"] for r in path),
                opening=" ".join(path[0]["end"]["current"]))


def run(primary, local, output):
    panels = [primary, local]
    digest = phase3.engine.u.digest
    for folder in panels:
        manifest = json.loads((folder / "replay.json").read_bytes())
        if manifest["activated"] or any(digest(Path(p)) != value for p, value in manifest["hashes"].items()):
            raise ValueError("Unverified inputs")
    annual = audit57.compare(output, panels)
    paths, _ = audit57.collect([folder / "replay.json" for folder in panels])
    if set(paths) != set(phase3.policies()) | set(p3_local.ARMS):
        raise ValueError("Incomplete panel")
    paths = {name: [r for r in rows if r["year"] == 2026] for name, rows in paths.items()}
    form = paths[phase3.FORM]
    market = archive()["seasonResult"]["raceResults"]
    metrics, projections = {}, []
    for name, path in paths.items():
        metrics[name] = summary(path, form)
        if name in (phase3.FORM, *p3_projection.POLICIES, "local_flat"):
            for r in path:
                if r["round"] > 1 and r["timing"] != "timed":
                    projections.append(dict(policy=name, round=r["round"], timing=r["timing"],
                                            **errors(r, market[str(r["round"])])))
    paired = pd.DataFrame(projections)
    paired.to_csv(output / "forecast_errors.csv", index=False)
    if any(len(group) != 16 for _, group in paired.groupby("policy")):
        raise ValueError("Changed fallback coverage")
    print(paired.groupby("policy")[["drivers", "constructors"]].mean())
    annual["vs_form"] = annual[2026] - annual.at[phase3.FORM, 2026]
    annual["prior_delta"] = annual.total - annual[2026] - (annual.at[phase3.FORM,"total"] - annual.at[phase3.FORM,2026])
    annual["panel"] = ["local" if name in p3_local.ARMS else "control" if name in (
        phase3.FORM, phase3.CONTROL) else "primary" for name in annual.index]
    result = annual.join(pd.DataFrame.from_dict(metrics, orient="index"))
    result.to_csv(output / "comparison.csv", index_label="policy")
    print(result[[2024, 2025, 2026, "vs_form", "prior_delta", "changed", "timed_delta", "fees"]].to_string())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("primary", "local", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    run(args.primary, args.local, args.output)
