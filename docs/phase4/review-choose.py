# Excerpt: choose() from scripts/p4_value.py (data only). ARMS cfg keys: horizon, scope, fade, tilt, budget, timed, holdwc. strength() returns 0 when weekend > horizon. adjust() tilts week points per asset type.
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
