# Excerpt of scripts/p4_value.py for review (data only)
def strength(cfg, weekend):
    """Tilt cap for the team's n-th played weekend (1-based), or 0 outside the window."""
    if weekend > cfg["horizon"]:
        return 0.
    if cfg["fade"] == "linear":
        return CAP * (cfg["horizon"] - weekend + 1) / cfg["horizon"]
    if cfg["fade"] == "half":
        return CAP * .5 ** (weekend - 1)
    return CAP


def factors(values, prices, cap):
    """Multipliers from p3_local.tilt's formula with a variable cap."""
    ratios = {c: v / prices[c] for c, v in values.items()}
    centre = median(ratios.values())
    n = len(values) ** .5
    return {c: min(cap, max(-cap, (ratios[c] - centre) / n)) for c in values}


def tilt(values, prices, cap, sign=1, shuffle=None, salt=()):
    """p3_local.tilt exactly for the plain arm; otherwise reversed or shuffled nulls."""
    if cap == CAP and sign == 1 and shuffle is None:
        return p3_local.tilt(values, prices)
    adj = factors(values, prices, cap)
    if shuffle is not None:
        codes = sorted(adj)
        rng = np.random.default_rng([shuffle, *salt])
        adj = dict(zip(codes, rng.permutation([adj[c] for c in codes])))
    return {c: v * (1 + sign * adj[c]) for c, v in values.items()}


class PriceModel:
    """Next-weekend price change from points per million, fitted only on completed weekends."""

    def __init__(self, year):
        self.pairs = {}
        for season in (year - 1, year):
            data, market, _ = d.read_market(Path.cwd(), season)
            rounds = sorted(market)
            for a, b in zip(rounds, rounds[1:]):
                fa, fb = ({x["code"]: x for x in d.active(market[n])} for n in (a, b))
                result = d.outcomes(data, a, d.active(market[a]))
                rows = [(x["asset_type"], result[c]["actual_points"] / x["price"], fb[c]["price"] - x["price"])
                        for c, x in fa.items() if c in fb and c in result]
                # Season key orders the previous year first; b is when the change became visible.
                self.pairs[(season, b)] = rows
        self.year = year
        self.cache = {}

    def fit(self, rnd, kind):
        key = (rnd, kind)
        if key not in self.cache:
            rows = [(x, y) for (s, b), part in self.pairs.items()
                    if s < self.year or b <= rnd for t, x, y in part if t == kind]
            x, y = np.array(rows).T
            slope, intercept = np.polyfit(x, y, 1)
            self.cache[key] = float(slope), float(intercept)
        return self.cache[key]

    def bonus(self, rnd, kind, values, prices, rounds_left):
        slope, intercept = self.fit(rnd, kind)
        change = {c: intercept + slope * v / prices[c] for c, v in values.items()}
        centre = median(change.values())
        weeks = min(max(rounds_left - 1, 0), BUDGET_ROUNDS)
        return {c: v + VALUE * weeks * (change[c] - centre) for c, v in values.items()}


def adjust(cfg, week, quote, rnd, cap, rounds_left, prices_model):
    """Apply the arm's tilt and budget term to one projected week, per asset type."""
    week = deepcopy(week)
    prices = {a["code"]: a["price"] for a in quote}
    groups = [cfg["scope"]] if cfg["pooled"] else [[k] for k in cfg["scope"]]
    for kinds in groups:
        assets = [a for k in kinds for a in week[k + "s"] if a["code"] in prices]
        values = {a["code"]: a["points"] for a in assets}
        if not values:
            continue
        if cfg["tilt"]:
            values = tilt(values, prices, cap, cfg["sign"], cfg["shuffle"], (quote[0]["season"], rnd, len(kinds[0])))
        if cfg["budget"]:
            values = prices_model.bonus(rnd, kinds[0], values, prices, rounds_left)
        for a in assets:
            a["points"] = values[a["code"]]
    return week


def season(year):
    weights = weight55.train()
    prices_model = PriceModel(year)
    cache = {}
    last_round = None

    def choose(policy, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner):
        nonlocal last_round
        if rnd != last_round:
            cache.clear()
            last_round = rnd
            if any(not cc57_form.before(field, (year, rnd)) for field in prior):
                raise ValueError("History overlaps the decision")
        cfg = ARMS[policy]
        weekend = state["played"] + 1
        cap = strength(cfg, weekend)
        opening = not state["played"]
        timed = models is not None
        active = cap > 0 or (cfg["budget"] and weekend <= cfg["horizon"])
        if timed and not cfg["timed"]:
            active = False
        signature = json.dumps(dict(cfg, cap=cap), sort_keys=True) if active else None
        holdwc = cfg["holdwc"] and active and not opening and not timed
        key = (signature, holdwc, json.dumps(state, sort_keys=True), boost)
        if key in cache:
            return deepcopy(cache[key])
        if timed:
            joint = challenge57.joint(models, weights, year, rnd)
            if active:
                joint = {k: [adjust(cfg, weeks[0], quote, rnd, cap, state["rounds_left"], prices_model),
                             *weeks[1:]] for k, weeks in joint.items()}
            result = engine.choose("opening_3", state, boost, quote, prior, events, rnd, last,
                                   joint, reference, rules)
            cache[key] = deepcopy(result)
            return result
        sprint = events[rnd]["sprint"]
        ref = engine.d.estimates(quote, prior, events[rnd])
        if opening:
            week = deepcopy(ref[0])
            for kind in ("driver", "constructor"):
                pool = [a for a in quote if a["asset_type"] == kind]
                values = eb55.project("eb_plain", pool, prior, sprint)
                for asset in week[kind + "s"]:
                    asset["points"] = values[asset["code"]]
            source = "eb_plain"
        else:
            week = cc57_form.project(cc57_form.PARAMS["form_own"], ref[0], quote, prior, sprint)
            source = "form_own"
        if active:
            week = adjust(cfg, week, quote, rnd, cap, state["rounds_left"], prices_model)
            source = policy
        report = engine.hybrid_report(week, state, prior, last, ref)
        if holdwc:
            report = deepcopy(report)
            for a in report["alternatives"]:
                if a["chip"] == "wildcard":
                    a["available"] = False
        plan = engine.d.calendar(report, quote, prior, events, rnd, state, last)
        chip = plan["recommended"]
        team = report["baseline"] if not chip else next(
            a["lineup"] for a in report["alternatives"] if a["chip"] == chip)
        result = report, dict(plan=plan, lineup=team, source=source, projection=week)
        cache[key] = deepcopy(result)
        return result

    return engine.replay(year, archive=eb55.ADAPTIVE, planners=dict.fromkeys(ARMS), chooser=choose,
                         fix_threshold=lambda p, h, n: eb55.threshold("fix_buffer", h, n))


