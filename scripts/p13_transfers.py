"""Hold each ordinary transfer batch once and replan the whole remaining 2026 season."""
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from scripts import phase9 as p, p4_price_audit, p8_check, p12_calibration

OUT = Path("outputs/phase13/transfers")


def hold(state, boost, quote, chosen):
    held = state["current"]
    market = {a["code"]: a for a in quote}
    if not set(held) <= market.keys():
        raise ValueError("Cannot hold an inactive asset")
    drivers = [c for c in held if market[c]["asset_type"] == "driver"]
    constructors = [c for c in held if c not in drivers]
    multiplier = chosen["boost"] if chosen["boost"] in drivers else boost
    if multiplier not in drivers or chosen["chip"] or not chosen["transfers"]:
        raise ValueError("Expected ordinary transfer with a valid multiplier")
    cost = round(sum(market[c]["price"] for c in held), 6)
    return dict(chosen, drivers=drivers, constructors=constructors, boost=multiplier,
                transfers=0, transfers_in=[], transfers_out=[], penalty=0, cost=cost,
                next_bank=state["bank"], next_free=2 + int(state["free_transfers"] > 0),
                expected_net=None)


def experiment(rounds):
    original = p.engine.replay
    forks = {"original__hold_" + str(n): n for n in rounds}

    def replay(year, *, chooser, **kwargs):
        def choose(name, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner):
            report, row = chooser(name, state, boost, quote, prior, events, rnd, last,
                                  models, reference, rules, planner=planner)
            if forks.get(name) == rnd:
                if row["reserve"]:
                    raise ValueError("Expected unreserved bank")
                team = hold(state, boost, quote, row["lineup"])
                report["baseline"] = team
                row.update(lineup=team, source="hold", rolling_steps=[])
                row["plan"]["post_q_hurdle"] = None
            return report, row

        return original(year, chooser=choose, **kwargs)

    policies = dict.fromkeys(["recent", *[f"hold_{n}" for n in rounds]], ("recent", ""))
    with patch.object(p, "MODES", ["original"]), patch.object(p.engine, "replay", replay):
        rows = p.season(2026, policies=policies)
    return {key: [r for r in rows if r["policy"] == name]
            for name, key in {"original__recent": 0, **forks}.items()}


def verify_prefix(ref, path, n):
    if any(dict(a, policy=b["policy"]) != b for a, b in zip(ref[:n-1], path[:n-1], strict=True)):
        raise ValueError("Prefix drift")
    left, right = ref[n-1], path[n-1]
    if (left["start"] != right["start"] or left["held_boost"] != right["held_boost"]
            or right["lineup"]["transfers"] or right["chip"]):
        raise ValueError("Invalid hold")


def run():
    digest = p.engine.u.digest
    if digest(p12_calibration.BASE) != p12_calibration.PIN or digest(p.BASE) != p.PIN:
        raise ValueError("Reference drift")
    ref = [r for r in json.loads(p12_calibration.BASE.read_bytes())["decisions"]
           if r["year"] == 2026 and r["policy"] == "original__recent"]
    raw, market, source = p.engine.d.read_market(Path.cwd(), 2026)
    if p.engine.u.archive(p.eb55.ADAPTIVE)[1]["2026"] != source:
        raise ValueError("Market drift")
    rounds, skipped = [], []
    for r in ref:
        if not r["chip"] and r["lineup"]["transfers"]:
            n = r["round"]
            inactive = set(r["start"]["current"]) - {a["code"] for a in p.engine.d.active(market[n])}
            if inactive:
                skipped.append(dict(round=n, inactive=" ".join(sorted(inactive))))
            else:
                rounds.append(n)
    paths = {}
    with ProcessPoolExecutor(3) as pool:
        for group in pool.map(experiment, [rounds[i::3] for i in range(3)]):
            if group[0] != ref:
                raise ValueError("Control mismatch")
            paths.update(group)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "paths.json").write_text(json.dumps(paths, allow_nan=False), encoding="utf8")
    scores, summary = {}, []
    for n, path in sorted(paths.items()):
        p8_check.validate(path, raw)
        scores[n] = list(p4_price_audit.check_path(path, raw, "original"))
        if not n:
            continue
        verify_prefix(ref, path, n)
        left, right = ref[n-1], path[n-1]
        immediate = right["net"] - left["net"]
        total = sum(r["net"] for r in path)
        delta = total - sum(r["net"] for r in ref)
        summary.append(dict(round=n, event=left["event"], incoming=" ".join(left["lineup"]["transfers_in"]),
                            outgoing=" ".join(left["lineup"]["transfers_out"]), immediate=immediate,
                            future=delta-immediate, delta=delta, total=total,
                            bank_delta=round(right["end"]["bank"]-left["end"]["bank"], 6),
                            free_delta=right["end"]["free_transfers"]-left["end"]["free_transfers"],
                            next_budget_delta=round(scores[n][n]["budget"]-scores[0][n]["budget"], 6) if n < len(ref) else None,
                            final_budget_delta=round(scores[n][-1]["budget"]-scores[0][-1]["budget"], 6)))
    pd.DataFrame(skipped, columns=["round","inactive"]).to_csv(OUT/"skipped.csv", index=False)
    pd.DataFrame([s for path in scores.values() for s in path]).to_csv(OUT/"verified.csv",index=False)
    table = pd.DataFrame(summary)
    table.to_csv(OUT/"summary.csv",index=False)
    print(table.to_string(index=False))


if __name__ == "__main__":
    run()
