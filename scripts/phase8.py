"""Offline full-path pricing sensitivity with separate spendable and actual cash."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import json
from statistics import median
from unittest.mock import patch
from pathlib import Path

from scripts import challenge57, eb55, p4_valuation, p7_boost, p8_select, phase6, weight55

engine = phase6.engine
BASE = Path("outputs/phase7/r1/replay.json")
PIN = "0500c5d09b337a6405f17b60c1c1ec42741c65b9830fdcc9b189d78364c2f67d"
MODES = p4_valuation.SCENARIOS
PACE = "pace_fixed"
VALUE = "local_yield_flex"
CONTROLS = ("local_yield", VALUE, PACE)
# Forecast source, cash treatment, DRS overlay
ARMS = {p: (p,"full","") for p in CONTROLS}
ARMS.update({
    "fixed_median": (PACE,"full","median"),
    "reserve": (PACE,"reserve",""),
    "reserve_median": (PACE,"reserve","median"),
    "claude_floor": (PACE,"adverse",""),
    "claude_median": (PACE,"adverse","median"),
    "reserve_gemma": (PACE,"reserve","gemma"),
    "selector": ("error","reserve","median"),
    "rank_selector": ("rank","reserve","median"),
})


def rank_choice(history):
    """Use realised points of the top five and two, without a budget, on earlier forecasts."""
    advantage = 0.
    for _, _, pace, value, actual in history:
        for kind, count in (("drivers",5),("constructors",2)):
            for sign, week in ((1,pace),(-1,value)):
                top = sorted(week[kind],key=lambda a:(-a["points"],a["code"]))[:count]
                advantage += sign * sum(actual[a["code"]] for a in top)
    return PACE if advantage >= 0 else VALUE


def budget_prices(rule, actual, last, inactive, prior):
    prices = actual.copy()
    for code in inactive:
        if rule == "reserve":
            prices[code] = min(actual[code],last[code])
        elif rule == "adverse":
            move = prior[-1][code]["price_change"] or 0
            prices[code] = min(actual[code],round(last[code]-abs(move),1))
    return prices, round(sum(actual[c]-prices[c] for c in inactive),6)


def settle_cash(team, rule, held, difference):
    """Return the next reserve. Limitless restores holdings without selling them."""
    team["budget"] = round(team["budget"] + held + difference,6)
    if team["restores"]:
        team["next_bank"] = round(team["next_bank"] + held,6)
        return held
    surplus = round(held + difference,6)
    team["next_bank"] = round(team["next_bank"] + surplus,6)
    return surplus if rule == "reserve" else 0.


def season(year, common=False):
    weights = weight55.train()
    data = json.loads(BASE.read_bytes())["decisions"]
    refs = {(r["year"],r["round"],r["policy"]):r for r in data if r["policy"] in CONTROLS}
    history = []
    def append(y, n, settled):
        ref = refs[y,n,PACE]
        if n > 1 and ref["timing"] != "timed":
            history.append((y,n,ref["projection"],refs[y,n,VALUE]["projection"],
                            {c:a["actual_points"] for c,a in settled.items()}))
    _, pins = engine.u.archive(eb55.ADAPTIVE)
    for y in range(2024,year+1):
        raw, market, pin = engine.d.read_market(Path.cwd(),y)
        if pin != pins[str(y)]:
            raise ValueError("Market drift")
        if y < year:
            for n in sorted(market):
                append(y,n,engine.d.outcomes(raw,n,engine.d.active(market[n])))
    arms = {mode+"__"+p:(mode,p) for mode in MODES for p in ARMS}
    reserves = dict.fromkeys(arms,0.)
    cache = {}
    current = 0
    def choose(name, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner):
        nonlocal current
        if current != rnd:
            if current:
                append(year,current,prior[-1])
            current = rnd
            cache.clear()
        mode, policy = arms[name]
        base, cash, drs = ARMS[policy]
        if base == "error":
            base = p8_select.choose(year,rnd,history)
        if base == "rank":
            base = rank_choice(history)
        actual = p4_valuation.sale_prices(market[rnd],prior,last,state["current"],mode)
        inactive = set(state["current"]) - {a["code"] for a in quote}
        prices, difference = budget_prices(cash,actual,last,inactive,prior)
        held = reserves[name]
        planning = dict(state,bank=round(state["bank"]-held,6))
        if planning["bank"] < 0:
            raise ValueError("Reserve exceeds cash")
        carry = (json.dumps(planning,sort_keys=True),tuple(sorted(prices.items())))
        if models is not None:
            joint = challenge57.joint(models,weights,year,rnd)
            if common and year == 2026 and rnd == 19:
                # The only active-driver mismatch with the matched official captures.
                quote = [a for a in quote if a["code"] != "HIR"]
                for weeks in joint.values():
                    for step in weeks:
                        step["drivers"] = [a for a in step["drivers"] if a["code"] != "HIR"]
            key = (carry,boost)
            if key not in cache:
                cache[key] = engine.choose("opening_3", planning, boost, quote, prior, events, rnd, prices,
                                           joint,reference,rules)
            report,row = deepcopy(cache[key])
            week = joint["equal"][0]
        else:
            frozen = refs[year,rnd,base]
            week = frozen["projection"]
            utility = phase6.flex(week,state["rounds_left"]) if rnd > 1 and base != "local_yield" else week
            key = (carry,json.dumps(utility,sort_keys=True))
            if key not in cache:
                ref = engine.d.estimates(quote,prior,events[rnd])
                report = engine.hybrid_report(utility,planning,prior,prices,ref)
                cache[key] = report,engine.d.calendar(report,quote,prior,events,rnd,planning,prices)
            report,calendar = deepcopy(cache[key])
            chip = calendar["recommended"]
            team = report["baseline"] if not chip else next(
                a["lineup"] for a in report["alternatives"] if a["chip"] == chip)
            row = dict(plan=calendar,lineup=team,projection=week,source=frozen["source"])
        team = row["lineup"]
        if drs and rnd > 1 and team["chip"] != "autopilot":
            dated = dict(week,season=year,round=rnd)
            sprint = events[rnd]["sprint"]
            if drs == "gemma":
                scores = {a["code"]:a["points"] for a in dated["drivers"]}
                for code in team["drivers"]:
                    points = [field[code]["actual_points"] / (1.25 if field[code]["sprint_points"] is not None else 1.)
                              for field in prior[-6:] if code in field and field[code]["season"] == year]
                    if points:
                        scores[code] = .4*scores[code] + .6*median(points)*(1.25 if sprint else 1.)
                order = sorted(team["drivers"],key=lambda c:(-scores[c],c))
                if team["triple"]:
                    team["triple"] = order.pop(0)
                team["boost"] = order[0]
            else:
                team["boost"],team["triple"] = p7_boost.pick(team,dated,prior,sprint)
        reserves[name] = settle_cash(team,cash,held,difference)
        if not team["chip"]:
            report["baseline"] = team
        else:
            next(a for a in report["alternatives"] if a["chip"] == team["chip"])["lineup"] = team
        row.update(reserve=reserves[name],selected=base)
        return report,row

    original_fix = engine.d.after_qualifying

    def post_q(report, event, field, prior, last):
        if common and year == 2026 and int(event["roundNumber"]) == 19:
            field = [a for a in field if a["code"] != "HIR"]
        return original_fix(report, event, field, prior, last)

    with patch.object(engine.d, "after_qualifying", post_q):
        rows = engine.replay(year,archive=eb55.ADAPTIVE,planners=dict.fromkeys(arms),chooser=choose,
                         fix_threshold=lambda p,h,left: None if h is None else eb55.threshold("fix_buffer",h,left))
    for r in rows:
        mode, policy = arms[r["policy"]]
        if mode == "original" and policy in CONTROLS and (not common or r["round"] < 19):
            check = {k:v for k,v in r.items() if k not in ("reserve","selected")}
            if dict(check,policy=policy) != refs[year,r["round"],policy]:
                raise ValueError(f"Control drift {year} {policy} {r['round']}")
    return rows


def run(folder):
    pins = {BASE:PIN, **weight55.PINS}
    digest = engine.u.digest
    if any(digest(p) != h for p,h in pins.items()):
        raise ValueError("Input drift")
    modules = (p7_boost,p8_select,p4_valuation,phase6,engine,engine.d,engine.h,engine.u,
               weight55,challenge57,eb55)
    hashes = {str(p):digest(p) for p in [*pins,Path(__file__),*(Path(m.__file__) for m in modules)]}
    folder.mkdir(parents=True,exist_ok=False)
    protocol = dict(activated=False,hashes=hashes,arms=ARMS,scenarios=MODES)
    (folder/"protocol.json").write_text(json.dumps(protocol,indent=2),encoding="utf8")
    with ProcessPoolExecutor(4) as pool:
        jobs = [pool.submit(season,y) for y in (2024,2025,2026)]
        restricted = pool.submit(season,2026,True)
        parts = [job.result() for job in jobs]
        common = restricted.result()
    if [r for r in common if r["round"]<19] != [r for r in parts[-1] if r["round"]<19]:
        raise ValueError("Pre-intervention drift")
    for r in common:
        if r["round"] == 19 and ("HIR" in r["lineup"]["drivers"] or (r["fix"] or {}).get("incoming")=="HIR"):
            raise ValueError("Disputed driver selected")
    if any(digest(Path(p)) != value for p,value in hashes.items()):
        raise ValueError("Source drift")
    rows = [r for part in parts for r in part]
    (folder/"common.json").write_text(json.dumps(common,allow_nan=False),encoding="utf8")
    (folder/"replay.json").write_text(json.dumps(dict(**protocol,decisions=rows),allow_nan=False),encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    run(parser.parse_args().folder)
