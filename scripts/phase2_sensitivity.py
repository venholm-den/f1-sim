"""Join independent driver scores to the existing squad without changing transfers."""
import argparse
import csv
import json
from pathlib import Path


def sensitivity(events, policy="form_own", reference="combo_joint"):
    by_year = {}
    for row in events:
        year, race = int(row["year"]), int(row["round"])
        rounds = by_year.setdefault(year, {})
        if race in rounds:
            raise ValueError("Duplicate round")
        rounds[race] = float(row[policy]) - float(row[reference])
    total = sum(sum(rounds.values()) for rounds in by_year.values())
    result = {}
    for year, rounds in by_year.items():
        if set(rounds) != set(range(1, len(rounds) + 1)):
            raise ValueError("Missing round")
        delta = sum(rounds.values())
        result[year] = dict(delta=delta, excluding_year=total - delta,
                            wins=sum(x > 0 for x in rounds.values()),
                            ties=sum(x == 0 for x in rounds.values()),
                            losses=sum(x < 0 for x in rounds.values()),
                            excluding_best_round=delta - max(rounds.values()))
    return result


def boosts(evidence, lineups):
    """Diagnostic only. Freeze the five selected drivers. Use alphabetical tie breaks."""
    timed = {row["round"]: row for row in evidence if "hybrid" in row}
    result = {}
    for row in lineups:
        if row["policy"] != "form_own" or row["timing"] != "timed":
            continue
        n = int(row["round"])
        if n in result or row["chip"] or row["fix"] or row["triple"]:
            raise ValueError("Expected one ordinary boost per weekend")
        source = timed[n]
        drivers = sorted(row["drivers"].split())
        if len(set(drivers)) != 5 or len(drivers) != 5 or row["boost"] not in drivers:
            raise ValueError("Invalid lineup")
        choices = {name: max(drivers, key=source[name].__getitem__)
                   for name in ("hybrid", "candidate")}
        actual = source["actual"]
        if actual[row["boost"]] != float(row["bonus"]):
            raise ValueError("Archived bonus differs from settlement")
        result[n] = dict(archived=row["boost"], **choices,
                         delta=actual[choices["candidate"]] - actual[choices["hybrid"]])
    if not result or result.keys() != timed.keys():
        raise ValueError("Missing paired decision")
    return result


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("drivers", type=Path)
    args = parser.parse_args()
    print(json.dumps(dict(
        sensitivity=sensitivity(read_csv(args.results / "events.csv")),
        boosts=boosts(json.loads(args.drivers.read_bytes()), read_csv(args.results / "lineups.csv")),
    ), indent=2, allow_nan=False))
