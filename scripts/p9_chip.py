"""Compare temporary chip gains in points while retaining the spending-aware squads."""
from scripts.p4c_chips import plan_from
from scripts.p6_forecast import _history
from src.fantasy_chip_strategy import _points


def adjust(report, calendar, week, prior, sprint):
    """Rescore Triple Boost and Limitless against the same no-chip lineup.

    The transfer utility charges for spending. That charge should not be
    multiplied by Triple Boost or applied to a temporary Limitless roster.
    Shrink the raw forecast toward up to six recent same-season outcomes,
    giving the forecast six starts of weight. Keep the future point schedule.
    """
    now, *future = [dict(row) for row in calendar["gains"]]
    recent = _history(week, prior)
    estimates = {}
    scale = 1.25 if sprint else 1.
    for asset in week["drivers"] + week["constructors"]:
        code = asset["code"]
        ordinary = [field[code]["actual_points"] - (field[code]["sprint_points"] or 0)
                    for field in recent if code in field and field[code]["actual_points"] is not None]
        estimates[code] = (6 * asset["points"] + scale * sum(ordinary)) / (6 + len(ordinary))

    def net(team):
        return _points(team, estimates) + team["penalty"]

    for option in report["alternatives"]:
        chip = option["chip"]
        if chip in ("triple_boost", "limitless") and chip in now and option["available"]:
            now[chip] = round(net(option["lineup"]) - net(report["baseline"]), 6)
    return dict(plan_from(report, now, future), gains=[now, *future])
