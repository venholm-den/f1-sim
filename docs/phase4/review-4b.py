# Excerpt from scripts/p4b_decision.py (data only). week: drivers/constructors lists of {code,price,points}. state: current (7 codes), bank, free_transfers. lineup: optimiser dict with drivers, constructors, boost, transfers, transfers_in/out, penalty, expected_net (includes boost points once more and penalty).
def capped(week, state, lineup, cap):
    """Best no-chip lineup with at most cap transfers, in the optimiser's lineup format."""
    ds, cs = _market(week["drivers"], week["constructors"])
    picks = pick_teams(ds, cs, current=state["current"], bank=state["bank"],
                       free_transfers=state["free_transfers"], max_transfers=cap, top=1)
    if not picks:
        return None
    pick = picks[0]
    points = {a["code"]: a["points"] for a in ds + cs}
    drivers = sorted(a["code"] for a in pick["drivers"])
    constructors = sorted(a["code"] for a in pick["constructors"])
    boost = max(drivers, key=lambda c: (points[c], c))
    moves = len(pick["transfers_in"])
    penalty = -10 * max(0, moves - state["free_transfers"])
    return dict(lineup, drivers=drivers, constructors=constructors, boost=boost, triple=None,
                transfers=moves, transfers_in=sorted(pick["transfers_in"]),
                transfers_out=sorted(pick["transfers_out"]), penalty=penalty, cost=pick["cost"],
                next_bank=pick["budget_left"], next_free=2 + int(moves < state["free_transfers"]),
                expected_net=round(sum(points[c] for c in drivers + constructors) + points[boost] + penalty, 6))


def apply_transfers(rule, week, state, lineup, dev=None):
    listed = {a["code"] for a in week["drivers"] + week["constructors"]}
    if not set(state["current"]) <= listed:
        return lineup  # an inactive held asset forces the optimiser's own repair
    free = state["free_transfers"]
    if rule == "hold":
        return capped(week, state, lineup, 0) or lineup
    if rule == "gate":
        # Keep the team unless the gain beats the standard error of the swapped assets' noise.
        moved = lineup["transfers_in"] + lineup["transfers_out"]
        if not moved:
            return lineup
        hold = capped(week, state, lineup, 0)
        spread = (sum(float(np.var(dev[c])) for c in moved if c in dev) / N_EFF) ** .5
        if hold and lineup["expected_net"] - hold["expected_net"] < spread:
            return hold
        return lineup
    paid = lineup["transfers"] - free
    if paid <= 0:
        return lineup
    alternative = capped(week, state, lineup, free)
    if alternative and lineup["expected_net"] - alternative["expected_net"] < MARGIN * paid:
        return alternative
    return lineup


def apply_boost(rule, week, lineup, dev):
    points = {a["code"]: a["points"] for a in week["drivers"]}
    q = 50 if rule == "median" else 25

    def score(c):
        x = dev.get(c)
        return points[c] + (float(np.percentile(x, q)) if x is not None and len(x) else 0.)

    chosen = max(lineup["drivers"], key=lambda c: (score(c), c))
    if chosen == lineup["boost"]:
        return lineup
    return dict(lineup, boost=chosen,
                expected_net=round(lineup["expected_net"] + points[chosen] - points[lineup["boost"]], 6))


