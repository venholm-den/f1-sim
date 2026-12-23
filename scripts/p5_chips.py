"""Offline continuation values for the season chip calendar."""
from statistics import mean, median

from scripts.p4c_chips import plan_from
from src.fantasy_chip_strategy import State, _lineup, _market

POLICIES = ("chip_recourse", "chip_timing")


def _neutral(asset, prior, sprint):
    """Approximate an ordinary next weekend at today's quoted prices."""
    code = asset["code"]
    recent = [field[code] for field in prior[-5:] if code in field]
    form = mean([asset["price"]] + [a["actual_points"] - (a["sprint_points"] or 0)
                                    for a in recent if a["actual_points"] is not None])
    current = asset["points"] / (1.25 if sprint else 1.)
    return dict(asset, points=(form + current) / 2)


def _continuation(now, report, week, prior, sprint):
    drivers, constructors = _market(week["drivers"], week["constructors"])
    ds = [_neutral(a, prior, sprint) for a in drivers]
    cs = [_neutral(a, prior, sprint) for a in constructors]
    listed = {a["code"] for a in ds + cs}
    values = {}

    def value(team):
        carried = report["current"] if team["restores"] else team["drivers"] + team["constructors"]
        if not set(carried) <= listed:
            # No quoted price to value a restored inactive holding.
            return None
        state = State(tuple(sorted(carried)), team["next_bank"], int(team["next_free"] == 3),
                      played=report["played"] + 1)
        if state not in values:
            pick = _lineup(ds, cs, state, team["next_free"], None, None, None)
            values[state] = pick["expected_net"]
        return values[state]

    baseline = value(report["baseline"])
    if baseline is None:
        return
    for option in report["alternatives"]:
        chip = option["chip"]
        if option["available"] and chip in now and chip != "final_fix":
            next_value = value(option["lineup"])
            if next_value is not None:
                now[chip] += .5 * (next_value - baseline)


def _smooth(future):
    """Shrink noisy calendar predictions without creating extra opportunities."""
    chips = {chip for row in future for chip in row if chip != "final_fix"}
    for chip in chips:
        centre = median(row[chip] for row in future if chip in row)
        for row in future:
            if chip in row and row[chip] > 0:
                row[chip] = (row[chip] + centre) / 2


def adjust(policy, report, base, week, prior, sprint):
    """Reassign the remaining inventory after pricing each current chip's aftereffects."""
    if policy not in POLICIES:
        raise ValueError("Unknown chip policy")
    now, *future = [dict(row) for row in base["gains"]]
    if future and set(now) - {"final_fix"}:
        _continuation(now, report, week, prior, sprint)
    if policy == "chip_timing":
        _smooth(future)
    return dict(plan_from(report, now, future), gains=[now, *future])
