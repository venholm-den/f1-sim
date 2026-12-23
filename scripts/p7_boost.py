"""Offline DRS selection on an already selected pre-lock roster."""
from math import isfinite
from statistics import median

from scripts.p6_forecast import _history


def pick(team, week, prior, sprint):
    """Shrink the recent ordinary-weekend median toward three forecast starts.

    Match the existing 1.25 sprint convention. For No Negative, add the
    historical protection uplift, shrunk toward zero by the same three starts.
    Preserve the incumbent on exact ties. No changes to lineups or transfers.
    """
    chip = team["chip"]
    if chip == "autopilot":
        return team["boost"], team["triple"]
    if "season" not in week:
        raise ValueError("Expected a dated pre-lock forecast")
    recent = _history(week, prior)
    points = {a["code"]: a["points"] for a in week["drivers"]}
    scale = 1.25 if sprint else 1.

    def rank(code):
        forecast = points[code]
        if not isfinite(forecast):
            raise ValueError("Invalid driver forecast")
        samples = []
        uplift = 0.
        for field in recent:
            if code not in field:
                continue
            row = field[code]
            if row["asset_type"] != "driver" or row["actual_points"] is None:
                continue
            factor = scale / (1.25 if row["sprint_points"] is not None else 1.)
            samples.append(row["actual_points"] * factor)
            if chip == "no_negative":
                uplift += row["protection"] * factor
        n = len(samples)
        score = (3 * forecast + n * median(samples) + uplift) / (n + 3) if n else forecast
        if not isfinite(score):
            raise ValueError("Invalid boost estimate")
        return -score, code != team["triple"], code != team["boost"], code

    ordered = sorted(team["drivers"], key=rank)
    if chip == "triple_boost":
        return ordered[1], ordered[0]
    return ordered[0], None
