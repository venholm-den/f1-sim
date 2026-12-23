"""Render the audited Phase 12 weekend ledger as a self-contained dashboard."""
import argparse
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

PRICES = ("original", "archive", "continuity")
YEARS = (2024, 2025, 2026)
FIELDS = "event timing fee bonus fix net boost triple chip team bank".split()


def dataset(rows):
    paths = defaultdict(dict)
    events = {}
    for row in rows:
        arm, year, price = row["arm"], int(row["year"]), row["scenario"]
        shared = {"True": True, "False": False}[row["common"]]
        rnd = int(row["round"])
        key = f"{year}_{price}" + ("_shared" if shared else "")
        path = paths[arm].setdefault(key, {})
        identity = row["event"], row["timing"]
        if rnd in path or events.setdefault((year, rnd), identity) != identity:
            raise ValueError("Duplicate round or inconsistent event")
        record = {k: row[k] for k in FIELDS}
        record["net"] = int(record["net"])
        path[rnd] = record

    expected = {f"{year}_{price}{suffix}": 23 if year == 2026 else 24
                for price in PRICES for year in YEARS
                for suffix in (("", "_shared") if year == 2026 else ("",))}
    if "recent" not in paths:
        raise ValueError("Missing recent control")
    totals = {}
    for arm, season in paths.items():
        if season.keys() != expected.keys():
            raise ValueError("Incomplete scenarios")
        totals[arm] = {}
        for key, size in expected.items():
            if set(season[key]) != set(range(1, size + 1)):
                raise ValueError("Incomplete rounds")
            season[key] = [season[key][n] for n in range(1, size + 1)]
            totals[arm][key] = sum(r["net"] for r in season[key])

    ranks = []
    for arm, scores in totals.items():
        prior = all(s >= totals["recent"][k] for k, s in scores.items() if not k.startswith("2026"))
        floor = min(s for k, s in scores.items() if k.startswith("2026"))
        aggregate = min(sum(scores[f"{y}_{p}"] for y in YEARS) for p in PRICES)
        ranks.append(dict(arm=arm, prior=prior, floor=floor, aggregate=aggregate,
                          passed=prior and floor > 6200, scores=scores))
    ranks.sort(key=lambda r: (not r["passed"], -r["floor"], -r["aggregate"], r["arm"]))
    return dict(ranks=ranks, paths=paths)


def report(folder):
    source = folder / "verified.csv"
    with source.open(newline="", encoding="utf-8-sig") as stream:
        data = dataset(csv.DictReader(stream))
    data["digest"] = hashlib.sha256(source.read_bytes()).hexdigest()
    payload = json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")
    target = folder / "dashboard.html"
    target.write_text(HTML.replace("@DATA@", payload), encoding="utf8")
    print(target)


HTML = r"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Fantasy replay · Phase 12</title>
<style>
*{box-sizing:border-box}body{--mint:#66efc3;--line:#293446;--muted:#a5b4ca;margin:0;background:#0d1320;color:#f4f7fd;font:15px/1.5 system-ui;font-variant-numeric:tabular-nums}
main{width:min(1200px,93%);margin:38px auto}h1,h2,p{margin:0 0 10px}h1{font-size:clamp(30px,5vw,54px);letter-spacing:-.05em}
h2{letter-spacing:-.035em;font-size:23px;margin-top:28px}p,small,label,footer{color:var(--muted)}
header{border-left:5px solid var(--mint);padding-left:20px}header b{letter-spacing:.14em;color:var(--mint);font-size:12px}
.cards,.filters{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:20px 0}
article,.box{background:#151e2e;border:1px solid var(--line);border-radius:12px}
article{padding:14px 18px}strong{display:block;font-size:27px;letter-spacing:-.03em}
.box{overflow:auto}table{border-collapse:collapse;width:100%;white-space:nowrap;font-size:14px}td,th{text-align:right;padding:10px 15px;border-bottom:1px solid var(--line)}
th{text-transform:uppercase;letter-spacing:.06em;font-size:11px;color:var(--muted);background:#1c2739}
td:first-child,th:first-child{text-align:left}tr.active{background:#223946}tr:hover{background:#213146}
button,select{background:#172237;color:inherit;border:1px solid #42516b;border-radius:7px;font:inherit;padding:8px;cursor:pointer}
button{background:none;border:none;color:var(--mint);padding:0;text-align:left}button:hover{text-decoration:underline}
label{min-width:0;font-size:13px}select{font-size:15px;color:white;width:100%;margin-top:4px}select:disabled{opacity:.6}
.up{color:var(--mint)}.down{color:#ff9b91}footer{overflow-wrap:anywhere;font-size:12px;margin-top:18px}
#bars{display:flex;gap:3px;align-items:end;height:90px;margin:16px 0}#bars button{flex:1;background:#63758e;min-width:0;border-radius:3px}
#bars .up{background:var(--mint)}#bars .down{background:#ff9b91}#bars button:hover{opacity:.7}
#weekly small{display:block}.box:focus-visible,button:focus-visible,select:focus-visible{outline:2px solid #87d8ff}
@media(max-width:770px){.cards,.filters{grid-template-columns:repeat(2,1fr);gap:8px}article{padding:10px}strong{font-size:22px}main{margin-top:22px}td,th{padding:9px}}
</style>
<main><header><b>RACE WORKBENCH &nbsp; / &nbsp; PHASE 12</b><h1>Fantasy season replay</h1>
<p>Historical research · 71 weekends · 2024–26</p></header>
<div class="cards" id="highlights"></div>
<h2>Strategy rankings</h2>
<p id="verdict"></p><p>Pass requires more than 6,200 points on all six 2026 paths and no loss to recent error at any 2024 or 2025 price. Passing strategies rank first, then the lowest 2026 score and the lowest three-season total at a common price on original rosters.</p>
<div class="box" tabindex="0"><table><thead><tr><th>Strategy</th><th>2026 floor</th><th>vs 6,201</th><th>2024–25 protected</th><th>3-year floor</th><th>Result</th></tr></thead><tbody id="ranking"></tbody></table></div>
<h2>Explore a season</h2>
<div class="filters">
<label>Strategy<select id="arm"></select></label>
<label>Season<select id="year"><option>2026</option><option>2025</option><option>2024</option></select></label>
<label>Pricing<select id="price"><option value="original">Last active</option><option value="archive">Archive</option><option value="continuity">Continuity</option></select></label>
<label>Roster<select id="roster"><option value="">Original</option><option value="_shared">Shared drivers</option></select></label></div>
<div id="stats" class="cards" aria-live="polite"></div>
<p id="insight" aria-live="polite"></p>
<p>Weekend differences against recent error. Select a bar to inspect the weekend. Teal shows gains, coral shows losses and grey shows ties.</p>
<div id="bars"></div>
<p>Selected strategy above recent error. Fees and chip effects are already included in net points.</p>
<div class="box" tabindex="0"><table><thead><tr><th>Weekend</th><th>Net</th><th>Change</th><th>Running gap</th><th>Fees</th><th>Chip</th><th>2× / 3×</th><th>Final Fix</th><th>Bank ($m)</th><th>Team</th></tr></thead><tbody id="weekly"></tbody></table></div>
<footer>Historical rosters and prices are reconstructed. Timed coverage refers to the underlying hybrid forecast. Other weekends rely on fallback estimates. This replay does not verify live availability or team submissions.<br>Verified ledger SHA-256 · <span id="hash"></span></footer>
</main>
<script type="application/json" id="data">@DATA@</script>
<script>
const by=id=>document.getElementById(id), {ranks,paths,digest}=JSON.parse(by('data').textContent);
const fmt=n=>n.toLocaleString('en-GB'), signed=n=>(n>0?'+':'')+fmt(n), color=n=>n>0?'up':n<0?'down':'';
const names={recent:'Recent error', carry:'Damped price drift', claude:'Claude price drift', qwen:'Qwen price risk',
 rolling_price:'Rolling prices',timed_shrink:'Triple Boost shrinkage',rolling_calibrated:'Rolling with calibration',
 calibrated:'Calibrated drivers',timed_discount:'Triple Boost discount',timed_priority:'Triple Boost priority',
 rolling_flat:'Rolling flat prices',defensive:'Downside only',growth:'Price growth',combined:'Growth + calibration'};
const display=s=>names[s]||s.replaceAll('_',' ');
function add(root,tag,text,cls=''){
 const e=document.createElement(tag);e.textContent=text;e.className=cls;root.append(e);return e;
}
by('hash').textContent=digest;
by('verdict').textContent=ranks.filter(x=>x.passed).length+' of '+ranks.length+' strategies passed.';
for(const r of ranks){
 by('arm').add(new Option(display(r.arm),r.arm));
 const row=add(by('ranking'),'tr','');
 const btn=add(add(row,'td',''),'button',display(r.arm));
 btn.onclick=()=>{by('arm').value=r.arm;render();by('arm').scrollIntoView({block:'center'})};
 add(row,'td',fmt(r.floor));add(row,'td',signed(r.floor-6201),color(r.floor-6201));
 add(row,'td',r.prior?'Yes':'No');add(row,'td',fmt(r.aggregate));add(row,'td',r.passed?'Pass':'Miss',r.passed?'up':'');
}
const peak=Math.max(...ranks.flatMap(r=>Object.entries(r.scores).filter(([k])=>k.startsWith('2026_')).map(([,v])=>v)));
const floor=Math.max(...ranks.map(r=>r.floor));
for(const [label,value] of [['Best 2026 floor',fmt(floor)],['Highest single path',fmt(peak)],['Points to beat 6,200',fmt(Math.max(0,6201-floor))],['Strategies tested',ranks.length]]){
 const item=add(by('highlights'),'article','');add(item,'small',label);add(item,'strong',value);
}
by('arm').value=(ranks.find(r=>r.arm==='timed_discount')||ranks.find(r=>r.arm!=='recent')||ranks[0]).arm;
function render(){
 const arm=by('arm').value, year=by('year').value, roster=by('roster');
 roster.disabled=year!=='2026';if(roster.disabled)roster.value='';
 const key=year+'_'+by('price').value+roster.value;
 const rows=paths[arm][key], base=paths.recent[key];
 [...by('ranking').children].forEach((tr,i)=>tr.classList.toggle('active',ranks[i].arm===arm));
 const delta=rows.map((r,i)=>r.net-base[i].net), max=Math.max(1,...delta.map(Math.abs));
 by('stats').replaceChildren();by('weekly').replaceChildren();by('bars').replaceChildren();
 let running=0;
 rows.forEach((r,i)=>{
   const b=base[i],d=delta[i], tr=add(by('weekly'),'tr','');
   running+=d;
   const bar=add(by('bars'),'button','',color(d));
   bar.title=r.event+' '+signed(d);bar.setAttribute('aria-label',bar.title);bar.style.height=4+86*Math.abs(d)/max+'px';
   bar.onclick=()=>{tr.scrollIntoView({block:'center'});tr.classList.add('active');setTimeout(()=>tr.classList.remove('active'),2000)};
   add(add(tr,'td','R'+(i+1)+' · '+r.event.replace(' Grand Prix','')),'small',r.timing==='timed'?'Timed':'Fallback');
   function pair(fn){add(add(tr,'td',fn(r)),'small',fn(b))}
   pair(x=>x.net);add(tr,'td',signed(d),color(d));add(tr,'td',signed(running),color(running));
   pair(x=>x.fee);pair(x=>display(x.chip||'—'));pair(x=>(x.boost||'—')+' / '+(x.triple||'—'));
   pair(x=>x.fix);pair(x=>Number(x.bank).toFixed(1));pair(x=>x.team);
 });
 function card(label,value,cls=''){const a=add(by('stats'),'article','');add(a,'small',label);add(a,'strong',value,cls)}
 const sum=a=>a.reduce((n,r)=>n+r.net,0);
 const i=delta.findIndex(d=>d!==0);
 const later=i<0?0:delta.slice(i+1).reduce((a,b)=>a+b,0);
 by('insight').textContent=i<0?'Every weekend matched the reference score.':
    'The first score change came at the '+rows[i].event+' ('+signed(delta[i])+'). Remaining weekends contributed '+signed(later)+' points, for a season difference of '+signed(running)+'.';
 card('Season points',fmt(sum(rows)));card('Recent error',fmt(sum(base)));card('Difference',signed(running),color(running));
 card('Timed weekends',rows.filter(r=>r.timing==='timed').length+' / '+rows.length);
}
document.querySelectorAll('select').forEach(e=>e.onchange=render);render();
</script></html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    report(parser.parse_args().folder)
