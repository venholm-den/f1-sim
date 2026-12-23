"""Retrospective one-decision diagnostics. Never fed into a replay policy."""
import csv
from hashlib import sha256
import json
from pathlib import Path

from scripts import p4_price_audit, phase5
from src.fantasy_chip_strategy import _points

SOURCE = Path("outputs/phase5/r1/replay.json")
PIN = "c1237daa0db3ffec488d370c7eb2407537ba6061a550d0f9c5a7b2d8e9c8272e"
CHIPS = ("triple_boost", "autopilot", "no_negative")


def swaps(team, state, markets, points):
    """Replace one unboosted slot, repricing all moves against the original holdings."""
    held = set(state["current"])
    codes = set(team["drivers"] + team["constructors"])
    floor = _points(team, points) + team["penalty"]
    unrestricted = team["chip"] in ("wildcard", "limitless")
    for kind, market in markets.items():
        for old in team[kind]:
            if team["chip"] != "autopilot" and old in (team["boost"], team["triple"]):
                continue
            for new in sorted(market.keys() - codes):
                cost = team["cost"] - market[old]["price"] + market[new]["price"]
                if team["chip"] != "limitless" and cost > team["budget"] + 1e-6:
                    continue
                moves = len((codes - {old} | {new}) - held) if held else 0
                fee = 0 if unrestricted else 10 * max(0, moves - state["free_transfers"])
                changed = {**team, kind: [new if c == old else c for c in team[kind]]}
                yield _points(changed, points) - fee - floor, f"{old} to {new}", fee


def diagnose(row, event):
    if row["fix"]:
        raise ValueError("This diagnostic requires a path without Final Fix")
    team = row["lineup"]
    markets = {kind: {a["abbreviation"]: a for a in event[kind]
                      if kind == "constructors" or a["isActive"]}
               for kind in ("drivers", "constructors")}

    def totals(key):
        return {c: sum(s["totalPoints"][key] for s in a["raceResult"].values())
                for market in markets.values() for c, a in market.items()}

    ordinary, clipped = totals("points"), totals("nnPoints")
    points = clipped if row["chip"] == "no_negative" else ordinary
    drivers = team["drivers"]
    boosts = [(0, "")]
    if row["chip"] != "autopilot":
        for boost in drivers:
            for triple in (drivers if team["triple"] else [None]):
                if triple != boost:
                    amended = dict(team, boost=boost, triple=triple)
                    delta = _points(amended, points) - _points(team, points)
                    boosts.append((delta, boost + (f" / {triple}" if triple else "")))
    gain, choice = max(boosts, key=lambda option: option[0])
    swap, move, fee = max([(0, "", -team["penalty"]), *swaps(team, row["start"], markets, points)],
                          key=lambda option: option[0])
    out = dict(round=row["round"], event=row["event"], timing=row["timing"], net=row["net"],
               chip=row["chip"], captain_gain=gain, best_double_triple=choice,
               transfer_gain=swap, move=move, original_fee=-team["penalty"], revised_fee=fee)
    if not row["chip"] or row["chip"] in CHIPS:
        plain = dict(team, chip=None, triple=None)
        standard = _points(plain, ordinary)
        out["chip_effect"] = _points(team, points) - standard
        if not row["chip"]:
            out["autopilot"] = max(ordinary[c] for c in drivers) - ordinary[team["boost"]]
            out["no_negative"] = _points(plain, clipped) - standard
            out["triple_boost"] = 2 * max(ordinary[c] for c in drivers if c != team["boost"])
    return out


def main():
    data = SOURCE.read_bytes()
    if sha256(data).hexdigest() != PIN:
        raise ValueError("Source changed")
    path = [r for r in json.loads(data)["decisions"] if r["year"] == 2026 and r["policy"] == "ridge_rank"]
    if [r["round"] for r in path] != list(range(1, 24)) or sum(r["net"] for r in path) != 5885:
        raise ValueError("Unexpected reference path")
    raw, _, source = phase5.engine.d.read_market(Path.cwd(), 2026)
    _, pins = phase5.engine.u.archive(phase5.eb55.ADAPTIVE)
    if source != pins["2026"]:
        raise ValueError("Market changed")
    list(p4_price_audit.check_path(path, raw, "original"))
    rows = [diagnose(r, raw["seasonResult"]["raceResults"][str(r["round"])]) for r in path]
    folder = Path("outputs/phase6")
    with (folder / "gap.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    notes = ["# Hindsight diagnostics for 2026 Ridge ranking", "",
             "23 rounds, 5,885 net. An extra 116 points would beat 6,000. "
             "Each comparison starts from the original path. Opportunities overlap and cannot be added. "
             "These calculations use outcomes unavailable at lock.", ""]
    for key, name, action in [("captain_gain", "Boost reassignment", "best_double_triple"),
                              ("transfer_gain", "One roster substitution", "move")]:
        ranked = sorted(rows, key=lambda r: -r[key])
        notes.append(f"## {name} | {sum(r[key] for r in rows):+g} across {sum(r[key]>0 for r in rows)} rounds")
        notes += [f"- R{r['round']} {r['event']} {r[action]} ({r[key]:+g})" for r in ranked[:5] if r[key] > 0]
        notes.append("")
    notes += ["Boosts stay on the same roster. Double and triple are jointly reassigned when applicable. "
              "Substitutions keep fixed boost names except for automatic Autopilot scoring. "
              "One slot changes from the selected lineup under the replay budget, active pool and recomputed fees. "
              "Future bank, holdings and transfer consequences are ignored. Opening selections and unrestricted "
              "rounds have no fee. These are isolated local opportunities.", "",
              "## Moving one chip to a blank weekend", "",
              "Keep the original double boost. For Triple Boost choose the best other driver in hindsight. "
              "Remove the original chip effect before comparing. Wildcard and Limitless change the feasible roster "
              "so their effects are left blank. The reference never used Final Fix.", ""]
    for chip in CHIPS:
        old, = [r for r in rows if r["chip"] == chip]
        best = max((r for r in rows if not r["chip"]), key=lambda r: r[chip])
        notes.append(f"- {chip} R{old['round']} ({old['chip_effect']:+g}) to R{best['round']} "
                     f"{best['event']} ({best[chip]:+g}) yields {best[chip]-old['chip_effect']:+g} net.")
    notes += ["", f"Input {SOURCE.as_posix()} SHA-256 {PIN}. Reproduce with python -m scripts.p6_gap."]
    (folder / "gap.md").write_text("\n".join(notes) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
