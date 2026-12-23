"""Two-round recourse and transfer carry tests for ordinary fallback decisions."""

from src.fantasy_chip_strategy import State, _lineup, _market
from src.fantasy_prices import projected_prices
from src.fantasy_team import pick_teams

POLICIES = ("move3_recourse", "move3_carry")


def _carry(ds, cs, state, original):
    """Best legal move that leaves one free transfer unused."""
    free = state["free_transfers"]
    if original["transfers"] < free:
        return original
    pick, = pick_teams(ds, cs, current=state["current"], bank=state["bank"],
                       free_transfers=free, max_transfers=free - 1, top=1)
    assets = pick["drivers"] + pick["constructors"]
    return dict(original, drivers=sorted(a["code"] for a in pick["drivers"]),
                constructors=sorted(a["code"] for a in pick["constructors"]),
                transfers=len(pick["transfers_in"]), transfers_in=pick["transfers_in"],
                transfers_out=pick["transfers_out"], boost=pick["boost"], penalty=0,
                cost=pick["cost"], next_bank=pick["budget_left"], next_free=3,
                expected_net=round(sum(a["points"] * (1 + int(a["code"] == pick["boost"]))
                                       for a in assets), 6))


def _growth(ds, cs, state, prices):
    """Generate a value-oriented proposal, restoring today's boost and expectations."""
    def adjusted(group):
        return [dict(a, points=a["points"] + prices[a["code"]] - a["price"]) for a in group]

    context = State(tuple(state["current"]), state["bank"], played=state["played"])
    candidate = _lineup(adjusted(ds), adjusted(cs), context, state["free_transfers"], None, None, None)
    points = {a["code"]: a["points"] for a in ds + cs}
    candidate["boost"] = max(candidate["drivers"], key=points.get)
    codes = candidate["drivers"] + candidate["constructors"] + [candidate["boost"]]
    candidate["expected_net"] = round(sum(points[c] for c in codes) + candidate["penalty"], 6)
    return candidate


def choose(policy, week, state, original, quote, prior, sprint):
    """Execute only the opening decision. Keep the existing optimiser on ties."""
    if policy not in POLICIES:
        raise ValueError("Unknown transfer policy")
    if (not state["current"] or not state["played"] or state["rounds_left"] <= 1
            or original.get("chip") or state["free_transfers"] < 1):
        return original
    ds, cs = _market(week["drivers"], week["constructors"])
    listed = {a["code"] for a in ds + cs}
    if listed != {a["code"] for a in quote} or not set(state["current"]) <= listed:
        return original
    carry = _carry(ds, cs, state, original)
    if policy == "move3_carry":
        # Assume a one-in-four chance of avoiding a ten-point fee next round.
        return max((original, carry), key=lambda t: t["expected_net"] + 2.5 * (t["next_free"] == 3))

    history = [a for field in prior for a in field.values()]
    prices = projected_prices(quote, history, 1)
    proposals = [original, carry, _growth(ds, cs, state, prices)]
    unique = {}
    for team in proposals:
        unique.setdefault(tuple(team["drivers"] + team["constructors"]), team)
    if len(unique) == 1:
        return original

    def forward(group):
        # Neutral next event. Remove approximate sprint uplift and regress halfway to price.
        return [dict(a, price=prices[a["code"]],
                     points=(a["points"] / (1.25 if sprint else 1) + a["price"]) / 2)
                for a in group]

    next_ds, next_cs = forward(ds), forward(cs)

    def value(item):
        codes, team = item
        projected = State(codes, team["next_bank"], played=state["played"] + 1)
        future = _lineup(next_ds, next_cs, projected, team["next_free"], None, None, None)
        return team["expected_net"] + 0.5 * future["expected_net"]

    return max(unique.items(), key=value)[1]
