"""Exploratory boost persistence design. Keep a shadow roster planner independent of bonus choices."""
import json
from pathlib import Path

from scripts import p12_fantasy, phase9

ROOT = Path("outputs/phase13")
SOURCE = ROOT / "r2"
OUTPUT = ROOT / "boost"
POLICIES = {"recent": ("recent", 0), "stable": ("constructor_half", 10),
            "tight": ("constructor_half", 5), "stable_only": ("recent", 10)}


def choose(row, incumbent, margin):
    team = row["lineup"]
    proposed = team["boost"]
    # Never change a conditional Final Fix decision or an already scheduled chip.
    if (not margin or row["timing"] == "timed" or row["chip"] or row["plan"]["chips"][0]
            or incumbent not in team["drivers"] or incumbent == proposed):
        return proposed
    points = {a["code"]: a["points"] for a in row["projection"]["drivers"]}
    return incumbent if points[proposed] - points[incumbent] < margin else proposed


def paths(source):
    output = []
    for year in sorted({r["year"] for r in source}):
        raw, market, pin = phase9.engine.d.read_market(Path.cwd(), year)
        if phase9.engine.u.archive(phase9.eb55.ADAPTIVE)[1][str(year)] != pin:
            raise ValueError("Market drift")
        for mode in phase9.MODES:
            for policy, (base, margin) in POLICIES.items():
                incumbent = None
                for row in source:
                    if row["year"] != year or row["policy"] != mode + "__" + base:
                        continue
                    picked = choose(row, incumbent, margin)
                    team = row["lineup"]
                    net = row["net"]
                    if picked != team["boost"]:
                        field = phase9.engine.d.active(market[row["round"]])
                        scores = {a["code"]: a["actual_points"] for a in field}
                        net += scores[picked] - scores[team["boost"]]
                    output.append(dict(row, policy=mode + "__" + policy, net=net, held_boost=incumbent,
                                       lineup=dict(team, boost=picked)))
                    if not team["restores"]:
                        incumbent = picked
    return output


def run():
    p12_fantasy.audit(SOURCE)
    data = json.loads((SOURCE / "replay.json").read_bytes())
    common = json.loads((SOURCE / "common.json").read_bytes())
    hashes = dict(data["hashes"])
    for file in (Path(__file__), SOURCE/"replay.json", SOURCE/"common.json"):
        hashes[str(file)] = phase9.engine.u.digest(file)
    protocol = dict(activated=False, hashes=hashes, arms=POLICIES, scenarios=phase9.MODES)
    OUTPUT.mkdir(exist_ok=False)
    for name, obj in (("protocol", protocol), ("replay", dict(protocol, decisions=paths(data["decisions"]))),
                      ("common", paths(common))):
        (OUTPUT / (name+".json")).write_text(json.dumps(obj, allow_nan=False), encoding="utf8")
    p12_fantasy.audit(OUTPUT)


if __name__ == "__main__":
    run()
