"""Phase 9 strategy and chip comparisons on fixed Phase 8 pricing and roster scenarios."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import json
from unittest.mock import patch
from pathlib import Path

from scripts import challenge57, eb55, p4_valuation, p4c_chips, p9_chip, p9_select, phase6, phase8, weight55

engine = phase6.engine
BASE = Path("outputs/phase7/r1/replay.json")
PIN = "0500c5d09b337a6405f17b60c1c1ec42741c65b9830fdcc9b189d78364c2f67d"
MODES = p4_valuation.SCENARIOS
PACE = "pace_fixed"
VALUE = "local_yield_flex"
REFERENCE = Path("outputs/phase8/r3")
CONTROLS = ("local_yield", VALUE, "reserve")
ARMS = {p: (p, "") for p in CONTROLS}
for selector in ("reserve", "coverage", "recent", "claude", "qwen"):
    if selector != "reserve":
        ARMS[selector] = (selector, "")
    ARMS[selector+"_chip"] = (selector,"predict")
ARMS["coverage_gemma"] = ("coverage","gemma")
ARMS["coverage_stress"] = ("stress","")


def select_source(selector, year, rnd, history, timed, sprint):
    if selector in ("local_yield", VALUE):
        return selector
    if selector == "reserve":
        return PACE
    if selector == "recent":
        return p9_select.choose(year,rnd,history)
    if selector in ("coverage", "stress"):
        # Stress flips the earliest fallback status to timed for the selector alone.
        count = sum(timed)
        if selector == "stress" and count < len(timed):
            count += 1
        return PACE if count * 2 < len(timed) else VALUE
    if selector == "qwen":
        window = timed[-8:]
        if len(window) < 8 or sprint or sum(window) <= 4:
            return VALUE
        return PACE if all(window) or not all(window[-2:]) else VALUE
    if selector != "claude":
        raise ValueError("Unknown selector")
    return VALUE


def margin_choice(timed, sprint, pace, value):
    reliability = (sum(timed)+1)/(len(timed)+2)
    trust = .5+.5*reliability
    margin = (.05 if sprint else .10)*max(1.,value)
    return PACE if (pace-value)*trust > margin else VALUE


def gemma(report,calendar):
    now, *future = [dict(row) for row in calendar["gains"]]
    for chip in now:
        if chip != "final_fix":
            now[chip] += sum(row.get(chip,0) for row in future) / max(1,len(now))
    return dict(p4c_chips.plan_from(report,now,future), gains=[now,*future])


def sale_prices(rows, prior, last, held, mode):
    # Limitless restores the original roster. An inactive holding may have
    # missed more than one race. Only apply the last active change once.
    if mode == "continuity":
        latest = {}
        for field in prior:
            latest.update(field)
        prior = [latest]
    return p4_valuation.sale_prices(rows, prior, last, held, mode)


def season(year, common=False, *, policies=None, adjust=None):
    policies = ARMS if policies is None else policies
    weights = weight55.train()
    data = json.loads(BASE.read_bytes())["decisions"]
    refs = {(r["year"],r["round"],r["policy"]):r for r in data if r["policy"] in phase8.CONTROLS}
    history, timed = [], []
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
    arms = {mode+"__"+p:(mode,p) for mode in MODES for p in policies}
    reserves = dict.fromkeys(arms,0.)
    cache = {}
    current = 0
    def choose(name, state, boost, quote, prior, events, rnd, last, models, reference, rules, *, planner):
        nonlocal current
        if current != rnd:
            if current:
                append(year,current,prior[-1])
                timed.append(refs[year,current,PACE]["timing"] == "timed")
            current = rnd
            cache.clear()
        mode, policy = arms[name]
        selector, chip_policy = policies[policy]
        sprint = events[rnd]["sprint"]
        base = select_source(selector, year, rnd, history, timed, sprint)
        if models is None and selector == "claude" and rnd > 1:
            def estimate(source):
                projection = refs[year,rnd,source]["projection"]
                if source not in comparisons:
                    ref = engine.d.estimates(quote,prior,events[rnd])
                    comparisons[source] = engine.hybrid_report(projection,state,prior,last,ref)["baseline"]["expected_net"]
                return comparisons[source]
            comparisons = {}
            base = margin_choice(timed, sprint, estimate(PACE), estimate(VALUE))
        cash = "reserve" if base == PACE or reserves[name] else "full"
        actual = sale_prices(market[rnd],prior,last,state["current"],mode)
        inactive = set(state["current"]) - {a["code"] for a in quote}
        prices, difference = phase8.budget_prices(cash,actual,last,inactive,prior)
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
            if adjust:
                joint["equal"][0] = adjust(policy, year, rnd, joint["equal"][0], prior)
            key = (carry, boost, json.dumps(joint["equal"][0], sort_keys=True) if adjust else None)
            if key not in cache:
                cache[key] = engine.choose("opening_3", planning, boost, quote, prior, events, rnd, prices,
                                           joint,reference,rules)
            report,row = deepcopy(cache[key])
            week = joint["equal"][0]
        else:
            frozen = refs[year,rnd,base]
            week = frozen["projection"]
            if adjust:
                week = adjust(policy, year, rnd, week, prior)
            utility = phase6.flex(week,state["rounds_left"]) if rnd > 1 and base != "local_yield" else week
            key = (carry,json.dumps(utility,sort_keys=True))
            if key not in cache:
                ref = engine.d.estimates(quote,prior,events[rnd])
                report = engine.hybrid_report(utility,planning,prior,prices,ref)
                cache[key] = report,engine.d.calendar(report,quote,prior,events,rnd,planning,prices)
            report,calendar = deepcopy(cache[key])
            if chip_policy == "predict":
                calendar = p9_chip.adjust(report,calendar,dict(week,season=year,round=rnd),prior,sprint)
            elif chip_policy == "gemma":
                calendar = gemma(report,calendar)
            chip = calendar["recommended"]
            team = report["baseline"] if not chip else next(
                a["lineup"] for a in report["alternatives"] if a["chip"] == chip)
            row = dict(plan=calendar,lineup=team,projection=week,source=frozen["source"])
        team = row["lineup"]
        reserves[name] = phase8.settle_cash(team,cash,held,difference)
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
    reference = REFERENCE / ("common.json" if common else "replay.json")
    frozen = json.loads(reference.read_bytes())
    old = frozen if common else frozen["decisions"]
    expected = {(r["policy"],r["round"]):r for r in old if r["year"]==year}
    for row in rows:
        if arms[row["policy"]][1] in CONTROLS and row != expected[row["policy"],row["round"]]:
            raise ValueError(f"Control drift {year} {row['policy']} R{row['round']}")
    return rows


def run(folder, *, policies=None, adjust=None, extra_pins=None):
    policies = ARMS if policies is None else policies
    pins = {BASE:PIN, **weight55.PINS,
            REFERENCE/"replay.json":"ca0849f09a1518dc2a9cbcc959a18ddda2cdf67273653e9483fb7a2d71187102",
            REFERENCE/"common.json":"77a542fd8abc4b45e33d30036ba15664c9c413230c6b42397c2e46d21058918d"}
    pins.update(extra_pins or {})
    digest = engine.u.digest
    if any(digest(p) != h for p,h in pins.items()):
        raise ValueError("Input drift")
    modules = (p4c_chips,p9_chip,p9_select,phase8,p4_valuation,phase6,engine,engine.d,engine.h,engine.u,
               weight55,challenge57,eb55)
    hashes = {str(p):digest(p) for p in [*pins,Path(__file__),*(Path(m.__file__) for m in modules)]}
    folder.mkdir(parents=True,exist_ok=False)
    protocol = dict(activated=False,hashes=hashes,arms=policies,scenarios=MODES)
    (folder/"protocol.json").write_text(json.dumps(protocol,indent=2),encoding="utf8")
    with ProcessPoolExecutor(4) as pool:
        jobs = [pool.submit(season,y,policies=policies,adjust=adjust) for y in (2024,2025,2026)]
        restricted = pool.submit(season,2026,True,policies=policies,adjust=adjust)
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
