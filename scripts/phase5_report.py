"""Verify Phase 5 budgets and score totals, then export paired season comparisons."""
import argparse
import json
from pathlib import Path

import pandas as pd

from scripts import p4_price_audit, phase5


def check(folder):
    replay = json.loads((folder / "replay.json").read_bytes())
    if replay["activated"] or any(phase5.engine.u.digest(Path(path)) != value
                                  for path, value in replay["hashes"].items()):
        raise ValueError("Phase 5 source changed")
    rows = replay["decisions"]
    verified = []
    _, pins = phase5.engine.u.archive(phase5.eb55.ADAPTIVE)
    for year in (2024, 2025, 2026):
        raw, _, source = phase5.engine.d.read_market(Path.cwd(), year)
        if source != pins[str(year)]:
            raise ValueError("Market changed")
        for policy in replay["arms"]:
            path = [r for r in rows if r["year"] == year and r["policy"] == policy]
            if [r["round"] for r in path] != list(range(1, len(raw["races"]) + 1)):
                raise ValueError("Incomplete season")
            audit = list(p4_price_audit.check_path(path, raw, "original"))
            for item, row in zip(audit, path, strict=True):
                team = row["lineup"]
                item.update(event=row["event"], chip=row["chip"] or "", timing=row["timing"],
                            team=" ".join(team["drivers"] + team["constructors"]),
                            boost=team["boost"], triple=team["triple"] or "",
                            swap=(" → ".join([row["fix"]["outgoing"], row["fix"]["incoming"]])
                                  if row["fix"] else ""))
                verified.append(item)
    frame = pd.DataFrame(verified)
    scores = pd.read_csv(folder / "leaderboard.csv", index_col="policy")
    totals = frame.groupby(["policy", "year"]).net.sum().unstack()
    if set(scores.index) != set(totals.index):
        raise ValueError("Incomplete leaderboard")
    for year in totals.columns:
        if not (scores.loc[totals.index, str(year)] == totals[year]).all():
            raise ValueError("Leaderboard mismatch")
    return scores, frame


def report(folder):
    scores, frame = check(folder)
    base = frame[frame.policy == "local_yield"].set_index(["year", "round"])
    frame = frame.join(base[["chip", "net"]], on=["year", "round"], rsuffix="_control")
    frame["gain"] = frame.net - frame.net_control
    frame.to_csv(folder / "verified.csv", index=False, encoding="utf-8-sig")
    scores = scores.reset_index()
    content = dict(scores=scores.to_dict("records"), rows=frame.to_dict("records"))
    html = PAGE.replace("DATA", json.dumps(content, allow_nan=False).replace("<", r"\u003c"))
    (folder / "dashboard.html").write_text(html, encoding="utf8")
    current = frame[frame.year == 2026]
    print(len(frame), "verified decisions")
    print(current[current.chip != current.chip_control].groupby("policy").gain.sum())
    print(current[current.swap != ""].groupby("policy").size())


PAGE = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>F1 Sim · Phase 5</title>
<style>
*{box-sizing:border-box}body{margin:auto;max-width:1140px;padding:28px 4vw;background:#0c121c;color:#edf3fc;font:16px/1.5 system-ui;font-variant-numeric:tabular-nums}
header{border-top:4px solid #ff675e;padding:18px 0;letter-spacing:2px;font-size:12px}h1{font-size:clamp(30px,5vw,54px);margin:0;line-height:1.12}
h2{font-size:21px;margin:28px 0 10px}p{color:#b5c6da}section{background:#151f2e;padding:16px;border:1px solid #364763;border-radius:12px}
.scroll{overflow:auto}table{width:100%;border-collapse:collapse;white-space:nowrap;font-size:14px}td,th{padding:7px;text-align:right;border-bottom:1px solid #324054}td:first-child,th:first-child{text-align:left}
button{color:inherit;background:none;border:none;cursor:pointer;font:inherit;padding:0}button:hover{text-decoration:underline}
.selected{background:#273d51}.up{color:#70eaca}.down{color:#ff998f}select{max-width:100%;background:#101824;color:inherit;font:inherit;padding:8px;border-radius:6px;margin:3px}
</style>
<header>F1 SIM / PHASE 5</header><h1 id=head></h1><p id=lead></p>
<section><select id=policy aria-label="Strategy"></select><select id=year aria-label="Season"><option>2026<option>2025<option>2024</select>
<p id=score></p><label><input type=checkbox id=changes checked> Only rounds with a score or chip change</label>
<div class=scroll><table><thead><tr><th>Event</th><th>Net</th><th>Δ</th><th>Running Δ</th><th>Chip</th><th>Control chip</th><th>Team</th><th>Final Fix</th></tr></thead><tbody id=rounds></tbody></table></div>
<p id=empty>All scores and chip choices matched the control.</p></section>
<h2>Season leaderboard</h2><p>Choose a strategy to inspect its decisions above. Deltas use the value draft control. A pass requires a 2026 gain and at least the control score in both earlier seasons.</p>
<div class=scroll><table><thead><tr><th>Strategy</th><th>2024</th><th>2025</th><th>2026</th><th>Δ 2026</th><th>Total</th><th>Pass</th></tr></thead><tbody id=board></tbody></table></div>
<p>Historical reconstruction using last active sale prices. The 2026 season has six timed hybrid weekends. Final Fix uses qualifying classification as a grid proxy. Prices, eligibility and publication times at the actual lock remain uncertain.</p>
<script>
const data=DATA, el=id=>document.getElementById(id), select=el('policy');
const fmt=v=>v.toLocaleString('en-GB'), signed=v=>(v>0?'+':'')+fmt(v);
const names={local_yield:'Value draft',ridge_rank:'Ridge ranking',adaptive_rank:'Pair accuracy',adaptive_value:'Value selection',error_blend:'Error blend',local_gate:'Recent error gate'};
function label(k){for(const [key,name] of Object.entries(names))if(k.startsWith(key))return name+({'':'',_joint:' + continuation + Fix',_chip_recourse:' + continuation',_chip_timing:' + smoothing',_peak:' + peak timing',_fix:' + Fix'}[k.slice(key.length)]??k);return k}
const leader=data.scores[0];
el('head').textContent=fmt(leader[2026])+' points · '+label(leader.policy);
el('lead').textContent=signed(leader.delta_2026)+' vs 5,711  /  '+signed(leader[2026]-6000)+' vs 6,000  /  '+data.scores.filter(s=>s.eligible).length+' pass the three-season rule';
function cell(tr,value,delta=false){const td=tr.insertCell();td.textContent=delta?signed(value):value;if(delta)td.className=value>0?'up':value<0?'down':'';}
for(const s of data.scores){
 select.add(new Option(label(s.policy),s.policy));
 const tr=el('board').insertRow(),btn=document.createElement('button');tr.id=s.policy;
 btn.textContent=label(s.policy);btn.onclick=()=>{select.value=s.policy;draw();select.scrollIntoView({block:'center'})};tr.insertCell().append(btn);
 for(const y of [2024,2025,2026])cell(tr,fmt(s[y]));cell(tr,s.delta_2026,true);cell(tr,fmt(s.total));cell(tr,s.policy==='local_yield'?'Control':s.eligible?'Yes':'No');
}
function draw(){
 const key=select.value,year=Number(el('year').value),body=el('rounds');body.replaceChildren();
 for(const s of data.scores)el(s.policy).classList.toggle('selected',s.policy===key);
 let gain=0,total=0;
 for(const r of data.rows.filter(r=>r.policy===key&&r.year===year)){
  total+=r.net;gain+=r.gain;if(el('changes').checked&&!r.gain&&r.chip===r.chip_control)continue;
  const tr=body.insertRow();cell(tr,'R'+r.round+' '+r.event);cell(tr,r.net);cell(tr,r.gain,true);cell(tr,gain,true);
  for(const v of [r.chip,r.chip_control,r.team,r.swap])cell(tr,v||'—');
 }
 el('score').textContent=fmt(total)+' points · '+signed(gain)+' vs control';el('empty').hidden=!!body.rows.length;
}
select.onchange=el('year').onchange=el('changes').onchange=draw;draw();
</script></html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    report(parser.parse_args().folder)
