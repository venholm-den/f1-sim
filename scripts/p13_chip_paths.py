"""Diagnostic only. Change exactly one chip decision then replan to season end."""
from pathlib import Path
import json
from unittest.mock import patch

import pandas as pd

from scripts import p4_price_audit, p8_check, phase9 as p
from scripts.p12_calibration import BASE, PIN
from src.fantasy_chip_calendar import schedule

OUT = Path("outputs/phase13/chip_paths")
TRIPLE = "triple_boost"


def cases(control):
    """Identify historical interventions, never a forecast selection rule."""
    result = {"recent": (0, None)}
    for row in control:
        n = row["round"]
        if row["chip"]:
            result[f"hold_{n}"] = n, None
        elif row["timing"] == "timed" and TRIPLE not in row["start"]["used"]:
            result[f"spend_{n}"] = n, TRIPLE
    return result


def force(report, row, action):
    if row["reserve"]:
        raise ValueError("Cannot exchange reserved cash")
    if action is None:
        team = report["baseline"]
    else:
        team = next(a["lineup"] for a in report["alternatives"]
                    if a["chip"] == action and a["available"])
    used = report["used"] + ([action] if action else [])
    now, *future = row["plan"]["gains"]
    tail = schedule(future, used)
    plan = dict(chips=[action, *tail["chips"]], recommended=action, post_q_hurdle=None,
                total=tail["total"] + now.get(action, 0), gains=[now, *future])
    return dict(row, plan=plan, lineup=team, rolling_steps=[], source="intervention")


def simulate(policies):
    engine_replay = p.engine.replay

    def replay(year, *, chooser, **kwargs):
        def choose(name, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner):
            report, row = chooser(name, state, boost, quote, prior, events, rnd, last,
                                  models, reference, rules, planner=planner)
            target, action = policies[name.split("__")[1]]
            if target == rnd:
                row = force(report, row, action)
            return report, row

        return engine_replay(year, chooser=choose, **kwargs)

    with patch.object(p.engine, "replay", replay), patch.object(p, "MODES", ("original",)):
        return p.season(2026, policies=dict.fromkeys(policies, ("recent", "")))


def summarize(path, control, n):
    for i, (trial, base) in enumerate(zip(path, control, strict=True), 1):
        if i <= n and (trial["start"] != base["start"] or trial["held_boost"] != base["held_boost"]):
            raise ValueError("Unequal starting state")
        if i < n and any(trial[k] != base[k] for k in ("chip", "lineup", "fix", "end", "net")):
            raise ValueError("Prefix drift")
    def total(rows):
        return sum(r["net"] for r in rows)
    def moves(rows):
        return sum(r["lineup"]["transfers"] for r in rows)
    def fees(rows):
        return sum(r["lineup"]["penalty"] for r in rows)
    def chips(rows):
        return " ".join(f"{r['round']}={r['chip']}" for r in rows if r["chip"])
    now, ref = path[n-1], control[n-1]
    return dict(round=n, event=now["event"], baseline=ref["chip"], alternative=now["chip"],
                immediate=now["net"]-ref["net"], downstream=total(path[n:])-total(control[n:]),
                delta=total(path)-total(control), score=total(path),
                transfers=moves(path)-moves(control), fees=fees(path)-fees(control),
                bank_after=round(now["end"]["bank"]-ref["end"]["bank"], 2),
                free_after=now["end"]["free_transfers"]-ref["end"]["free_transfers"],
                inventory=chips(path))


def main():
    if p.engine.u.digest(BASE) != PIN or p.engine.u.digest(p.BASE) != p.PIN:
        raise ValueError("Pinned replay changed")
    control = [r for r in json.loads(BASE.read_bytes())["decisions"]
               if r["year"] == 2026 and r["policy"] == "original__recent"]
    policies = cases(control)
    rows = simulate(policies)
    raw, _, _ = p.engine.d.read_market(Path.cwd(), 2026)
    ledger, summary = [], []
    for name, (n, action) in policies.items():
        path = [r for r in rows if r["policy"] == "original__" + name]
        p8_check.validate(path, raw)
        ledger.extend(p4_price_audit.check_path(path, raw, "original"))
        if not n:
            if path != control:
                raise ValueError("Control drift")
        else:
            if path[n-1]["chip"] != action:
                raise ValueError("Action mismatch")
            summary.append(summarize(path, control, n))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT/"decisions.json").write_text(json.dumps(rows, allow_nan=False), encoding="utf8")
    pd.DataFrame(ledger).to_csv(OUT/"verified.csv", index=False)
    frame = pd.DataFrame(summary)
    frame.to_csv(OUT/"summary.csv", index=False)
    print(frame.to_string(index=False))


if __name__ == "__main__":
    main()
