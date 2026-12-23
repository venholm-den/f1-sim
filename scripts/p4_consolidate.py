"""Consolidate every Phase 4 screen into one leaderboard and an interactive research dashboard.

Reads existing replay, leaderboard and metrics outputs only; replays nothing and changes no evidence.
"""
import argparse
import csv
from collections import defaultdict
import json
import math
from pathlib import Path

BENCH = {2024: 5074, 2025: 5665, 2026: 5711}
SOURCES = [  # phase, replay folder, metrics summary, default role
    ("Phase 4", "outputs/phase4/r1", "outputs/phase4-final/metrics-phase4", "challenger"),
    ("Phase 4 (post hoc)", "outputs/phase4/x1", "outputs/phase4-final/metrics-phase4x", "exploratory"),
    ("Phase 4B", "outputs/phase4b/r1", "outputs/phase4b/r1/metrics", "challenger"),
    ("Phase 4B (post hoc)", "outputs/phase4b/locked", "outputs/phase4-final/metrics-phase4b-locked", "exploratory"),
    ("Phase 4C", "outputs/phase4c/r1", "outputs/phase4-final/metrics-phase4c", "challenger"),
]
DESCRIPTIONS = {
    "local_yield": "Benchmark: Qwen4 opening value draft, form projection afterwards",
    "form_own": "Phase 2 form control",
    "combo_joint": "Pinned joint reference path",
    "v3": "Value tilt weekends 1-3", "v5": "Value tilt weekends 1-5",
    "v5_fallback": "Value tilt weekends 1-5, untimed only", "v5_fade": "Value tilt fading linearly",
    "v5_halflife": "Value tilt halving each weekend (Qwen4)", "v5_pooled": "One value median across markets (Qwen4)",
    "v5_drivers": "Value tilt on drivers only", "v5_constructors": "Value tilt on constructors only",
    "b5": "Price-growth term only", "v5_budget": "Value tilt plus price-growth term",
    "v5_holdwc": "Value tilt, Wildcard held to weekend 6",
    "x_v2": "Value tilt weekends 1-2", "x_v2_fallback": "Value tilt weekends 1-2, untimed only",
    "x_open_con5": "Opening both markets, constructors weekends 2-5",
    "x_open_con5_fallback": "As above, untimed only",
    "ridge": "Phase 3 ridge correction", "ridge_rank": "Ridge ordering with form magnitudes",
    "downside": "Projection minus downside semideviation", "eb_shrink": "Noise-weighted shrink to median",
    "team_sum": "Constructor from its drivers' projections",
    "boost_median": "Boost on median outcome", "boost_q25": "Boost on 25th-percentile outcome",
    "transfer_margin": "Paid transfer needs 5 points per move (never fired)",
    "transfer_gate": "Transfer only if gain beats noise (Qwen4)", "risk_combo": "Downside + team sum + margin",
    "ff_plain": "Final Fix threshold = hurdle", "ff_decay": "Final Fix threshold decays late",
    "ff_low5": "Final Fix threshold 5", "cal_discount": "Future chip gains discounted 5% per weekend",
    "cal_reserve": "Reserve table on this week's chip gains", "cal_sd": "Chip gain minus 0.5 x spread",
    "cal_se_gate": "Skip chip if spread > half gain (Qwen4)", "wc_multi": "Wildcard worth 1.75 weeks",
    "wc_value": "Wildcard squad from value-tilted points", "combo": "ff_decay + cal_sd + wc_multi + wc_value",
    "rr": "ridge_rank base (Phase 4B path)", "rr_ff_decay": "ridge_rank + Final Fix decay",
    "rr_wc_multi": "ridge_rank + multi-week Wildcard", "rr_combo": "ridge_rank + combo",
}
METRICS = ("driver_mae", "driver_spearman", "driver_topk", "driver_pairs", "constructor_mae", "regret")


def role(phase, policy, default):
    if policy == "local_yield":
        return "benchmark"
    if policy in ("form_own", "combo_joint"):
        return "control"
    if policy.startswith(("null_", "lock_null_")):
        return "null"
    if policy == "rr":
        return "reference"
    return default


def number(value):
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) else x


def collect():
    arms, curves, seen = [], {}, set()
    for phase, folder, metrics_dir, default in SOURCES:
        folder = Path(folder)
        board = {r["policy"]: r for r in csv.DictReader((folder / "leaderboard.csv").open(encoding="utf8"))}
        metrics = {}
        summary = Path(metrics_dir) / "prediction_summary.csv"
        if summary.exists():
            metrics = {r["policy"]: r for r in csv.DictReader(summary.open(encoding="utf8"))}
        rows = json.loads((folder / "replay.json").read_bytes())["decisions"]
        nets = defaultdict(dict)
        for r in rows:
            season = nets[(r["policy"], r["year"])]
            if r["round"] in season:
                raise ValueError(f"Duplicate weekend in {folder} for {r['policy']}")
            season[r["round"]] = r["net"]
        for policy, totals in board.items():
            for year, count in ((2024, 24), (2025, 24), (2026, 23)):
                season = nets[policy, year]
                if set(season) != set(range(1, count + 1)) or sum(season.values()) != float(totals[str(year)]):
                    raise ValueError(f"Invalid ledger in {folder} for {policy} {year}")
                if policy == "local_yield" and sum(season.values()) != BENCH[year]:
                    raise ValueError(f"Benchmark changed in {folder} for {year}")
        for policy, b in board.items():
            if policy in ("local_yield", "combo_joint", "form_own") and policy in seen:
                continue
            seen.add(policy)
            r = role(phase, policy, default)
            pts = {y: int(float(b[str(y)])) for y in BENCH}
            key = f"{phase}|{policy}"
            eligible = (r == "challenger" and pts[2024] >= BENCH[2024] and pts[2025] >= BENCH[2025]
                        and pts[2026] > BENCH[2026])
            m = metrics.get(policy, {})
            arms.append(dict(key=key, phase="Benchmark" if r == "benchmark" else phase, policy=policy,
                             description=DESCRIPTIONS.get(policy, ""), role=r, eligible=eligible,
                             **{str(y): pts[y] for y in BENCH}, total=sum(pts.values()),
                             d2024=pts[2024] - BENCH[2024], d2025=pts[2025] - BENCH[2025],
                             d2026=pts[2026] - BENCH[2026], **{k: number(m.get(k)) for k in METRICS},
                             source=str(folder).replace("\\", "/")))
            curve = {}
            for y in BENCH:
                own, base = nets.get((policy, y), {}), nets.get(("local_yield", y), {})
                total, points = 0., []
                for n in sorted(own):
                    total += own[n] - base[n]
                    points.append([n, round(total, 1)])
                curve[y] = points
            curves[key] = curve
    return arms, curves


def write_tables(arms, out):
    cols = ["phase", "policy", "role", "eligible", "2024", "2025", "2026", "total", "d2024", "d2025", "d2026",
            *METRICS, "description", "source"]
    order = sorted(arms, key=lambda a: (-a["2026"], -a["total"]))
    with (out / "leaderboard.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(order)
    fmt = lambda v, p=2: "—" if v is None else f"{v:.{p}f}"
    lines = ["| Phase | Arm | Role | 2024 | 2025 | 2026 | Δ 2026 vs 5,711 | Driver MAE | Spearman | Regret |",
             "|---|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for a in order:
        lines.append(f"| {a['phase']} | {a['policy']} | {a['role']}{' ✓' if a['eligible'] else ''} | {a['2024']:,} | "
                     f"{a['2025']:,} | {a['2026']:,} | {a['d2026']:+,} | {fmt(a['driver_mae'])} | "
                     f"{fmt(a['driver_spearman'], 3)} | {fmt(a['regret'], 1)} |")
    (out / "leaderboard.md").write_text("\n".join(lines) + "\n", encoding="utf8")


PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Phase 4 research dashboard</title>
<style>
:root{--surface:#fff;--page:#f9f9f9;--ink:#191919;--ink2:#666;--grid:#e7e7e7;--axis:#c2c2c2;--gain:#257de0;--loss:#ec4647;--mid:#efefef;--line:#257de0}
@media (prefers-color-scheme:dark){:root{--surface:#191919;--page:#0b0b0b;--ink:#efefef;--ink2:#9c9c9c;--grid:#303030;--axis:#474747;--gain:#338ced;--loss:#eb6263;--mid:#2c2c2c;--line:#338ced}}
*{box-sizing:border-box}body{margin:0;background:var(--page);color:var(--ink);font:14px/1.45 system-ui,sans-serif}
main{max-width:1180px;margin:0 auto;padding:20px}h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:0 0 8px}
.sub{color:var(--ink2);margin:0 0 16px}.card{background:var(--surface);border-radius:8px;padding:16px;margin-bottom:16px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px}.kpi b{display:block;font-size:26px}.kpi span{color:var(--ink2)}
.filters{display:flex;flex-wrap:wrap;gap:12px;align-items:center;margin-bottom:12px}select,label{font:inherit;color:var(--ink)}select{background:var(--surface);border:1px solid var(--axis);border-radius:6px;padding:4px 8px}
svg text{fill:var(--ink2);font-size:12px}.tip{position:fixed;pointer-events:none;background:var(--surface);color:var(--ink);border:1px solid var(--axis);border-radius:6px;padding:8px 10px;font-size:12px;display:none;max-width:320px;box-shadow:0 2px 8px #0003}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{padding:6px 8px;border-bottom:1px solid var(--grid);text-align:left;white-space:nowrap}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
tbody tr{cursor:pointer}tbody tr:hover,tbody tr.sel{background:var(--mid)}tbody tr.sel td:first-child{box-shadow:inset 3px 0 var(--line)}.wrap{overflow-x:auto}.pos{color:var(--ink)}.tag{font-size:11px;border:1px solid var(--axis);border-radius:10px;padding:1px 6px;color:var(--ink2)}
ul{margin:4px 0 0 18px;padding:0}li{margin:2px 0}
</style></head><body><main>
<h1>Phase 4 research dashboard</h1>
<p class="sub">Offline chronological replays 2024–2026 against the 5,711-point benchmark. Nothing here was activated; the scheduled forecast task stayed paused.</p>
<div class="card kpis" id="kpis"></div>
<div class="card"><div class="filters">
<label>Phase <select id="phase"></select></label>
<label>Show <select id="roles"><option value="main">Benchmark, controls and challengers</option><option value="all">Everything incl. post hoc and nulls</option><option value="null">Nulls only</option></select></label>
<label>Sort <select id="sort"><option value="d2026">2026 points</option><option value="total">2024–26 total</option><option value="driver_mae">Driver MAE</option><option value="regret">Lineup regret</option></select></label>
</div>
<h2 id="barTitle">2026 change against 5,711</h2><div id="bars"></div></div>
<div class="card"><h2 id="lineTitle">Cumulative change by round</h2>
<div class="filters"><label>Season <select id="season"><option>2026</option><option>2025</option><option>2024</option></select></label><span class="sub" style="margin:0">Click a table row to choose the arm.</span></div>
<div id="line"></div></div>
<div class="card"><h2>Leaderboard and prediction accuracy</h2><div class="wrap"><table id="table"></table></div>
<p class="sub" style="margin-top:8px">Accuracy covers the 21 untimed post-opening weekends (2026: 16, 2025: 3, 2024: 2). Arms that change chips, boosts or transfers share the benchmark's projection, so their accuracy equals it. Regret = hindsight-optimal 5+2 minus the projection's own unconstrained team, at the benchmark's budget. ✓ = passes the pre-registered candidate rule (none do).</p></div>
<div class="card"><h2>Reading the results</h2><ul id="notes"></ul></div>
</main><div class="tip" id="tip"></div>
<script>
const D=DATA;const $=id=>document.getElementById(id);const tip=$('tip');
const fmt=v=>v==null?'—':v.toLocaleString('en-GB');const sg=v=>(v>0?'+':v<0?'−':'±')+Math.abs(v).toLocaleString('en-GB');
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
let selected=D.arms.find(a=>a.policy==='ridge_rank').key;
const phases=['All',...new Set(D.arms.map(a=>a.phase))];$('phase').innerHTML=phases.map(p=>`<option>${esc(p)}</option>`).join('');
function show(e,html){tip.innerHTML=html;tip.style.display='block';const x=Math.min(e.clientX+14,innerWidth-330);tip.style.left=x+'px';tip.style.top=(e.clientY+14)+'px'}
function hide(){tip.style.display='none'}
function visible(){const p=$('phase').value,r=$('roles').value;return D.arms.filter(a=>(p==='All'||a.phase===p||a.role==='benchmark')&&(r==='all'||(r==='null'?a.role==='null'||a.role==='benchmark':['benchmark','control','challenger','reference'].includes(a.role))))}
function sorted(list){const k=$('sort').value;const asc=k==='driver_mae'||k==='regret';return [...list].sort((a,b)=>{const x=a[k],y=b[k];if(x==null)return 1;if(y==null)return -1;return asc?x-y:y-x})}
function kpis(){const ch=D.arms.filter(a=>a.role==='challenger');const best=[...D.arms].sort((a,b)=>b['2026']-a['2026'])[0];const elig=D.arms.filter(a=>a.eligible);
$('kpis').innerHTML=`<div class="kpi"><span>Benchmark 2026</span><b>5,711</b><span>local_yield · 5,074 / 5,665 earlier</span></div>
<div class="kpi"><span>Highest 2026 score</span><b>${fmt(best['2026'])}</b><span>${esc(best.policy)} · ${sg(best.d2024)} in 2024, ${sg(best.d2025)} in 2025</span></div>
<div class="kpi"><span>Eligible improvements</span><b>${elig.length}</b><span>beat 5,711 without losing 2024 or 2025</span></div>
<div class="kpi"><span>Primary challengers</span><b>${ch.length}</b><span>${D.arms.filter(a=>a.role==='exploratory').length} exploratory · ${D.arms.filter(a=>a.role==='null').length} nulls · 3 controls/references</span></div>`}
function bars(){const list=sorted(visible());const W=Math.max(320,$('bars').clientWidth),row=22,L=W<600?118:230,R=W<600?44:70,H=list.length*row+30;const vals=list.map(a=>a.d2026);
const span=(Math.max(0,...vals)-Math.min(0,...vals))||1,pad=Math.max(span*.12,60*span/(W-L-R));const lo=Math.min(0,...vals)-(Math.min(...vals)<0?pad:0),hi=Math.max(0,...vals)+(Math.max(...vals)>0?pad:0);const x=v=>L+(v-lo)/(hi-lo||1)*(W-L-R);const z=x(0);
const up=list.filter(a=>a.d2026>0),top=[...list].sort((a,b)=>b.d2026-a.d2026)[0],el=list.filter(a=>a.eligible).length;
$('barTitle').textContent=`2026 change against 5,711 — ${up.length} of ${list.length} shown arms gain in 2026, ${el} pass the candidate rule`;
let s=`<svg width="100%" viewBox="0 0 ${W} ${H}" role="img" aria-label="Horizontal bars of 2026 points minus 5,711 for ${list.length} arms. Largest: ${esc(top.policy)} ${sg(top.d2026)}. ${up.length} arms above zero; ${el} pass the candidate rule. Full values in the table below.">`;
(W<600?[Math.min(0,...vals),0,Math.max(0,...vals)]:[Math.min(0,...vals),Math.min(0,...vals)/2,0,Math.max(0,...vals)/2,Math.max(0,...vals)]).filter(v=>W>=600||v===0||Math.abs(x(v)-x(0))>34).filter((v,i,a)=>a.indexOf(v)===i).forEach(v=>{s+=`<line x1="${x(v)}" x2="${x(v)}" y1="0" y2="${H-24}" stroke="var(--grid)"/><text x="${x(v)}" y="${H-8}" text-anchor="middle">${sg(Math.round(v))}</text>`});
list.forEach((a,i)=>{const y=i*row+4,w=Math.abs(x(a.d2026)-z),bx=Math.min(x(a.d2026),z);const c=a.d2026>=0?'var(--gain)':'var(--loss)';
s+=`<g data-k="${esc(a.key)}"><rect x="0" y="${y-2}" width="${W}" height="${row}" fill="transparent"/><text x="${L-8}" y="${y+12}" text-anchor="end" style="fill:var(--ink)">${esc(a.policy)}${a.role==='null'?' (null)':a.role==='exploratory'?' (post hoc)':''}</text>
<rect x="${bx}" y="${y+2}" width="${Math.max(w,1)}" height="${row-8}" rx="3" fill="${c}"/><text x="${a.d2026>=0?x(a.d2026)+6:x(a.d2026)-6}" y="${y+12}" text-anchor="${a.d2026>=0?'start':'end'}">${sg(a.d2026)}</text></g>`});
s+=`<line x1="${z}" x2="${z}" y1="0" y2="${H-24}" stroke="var(--axis)" stroke-width="1.5"/></svg>`;$('bars').innerHTML=s;
$('bars').querySelectorAll('g[data-k]').forEach(g=>{const a=D.arms.find(r=>r.key===g.dataset.k);g.onmousemove=e=>show(e,`<b>${esc(a.policy)}</b> · ${esc(a.phase)}<br>${esc(a.description)}<br>2024 ${fmt(a['2024'])} (${sg(a.d2024)}) · 2025 ${fmt(a['2025'])} (${sg(a.d2025)})<br>2026 <b>${fmt(a['2026'])}</b> (${sg(a.d2026)})`);g.onmouseleave=hide;g.onclick=()=>{selected=a.key;draw()}})}
function line(){const a=D.arms.find(r=>r.key===selected),y=$('season').value,pts=(D.curves[selected]||{})[y]||[];$('lineTitle').textContent=`Cumulative change against local_yield by round — ${a.policy}, ${y}`;
const W=Math.max(320,$('line').clientWidth),H=260,L=W<600?44:56,R=20,T=14,B=30;if(!pts.length){$('line').innerHTML='<p class="sub">No rounds.</p>';return}
const xs=pts.map(p=>p[0]),ys=pts.map(p=>p[1]);const lo=Math.min(0,...ys),hi=Math.max(0,...ys)||1;const X=n=>L+(n-xs[0])/((xs[xs.length-1]-xs[0])||1)*(W-L-R),Y=v=>T+(hi-v)/((hi-lo)||1)*(H-T-B);
let s=`<svg width="100%" viewBox="0 0 ${W} ${H}" role="img" aria-label="Line of cumulative points minus the benchmark for ${esc(a.policy)} in ${y}, ending at ${sg(Math.round(ys[ys.length-1]))} after round ${xs[xs.length-1]}.">`;
[lo,(lo+hi)/2,hi].forEach(v=>{s+=`<line x1="${L}" x2="${W-R}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--grid)"/><text x="${L-6}" y="${Y(v)+4}" text-anchor="end">${sg(Math.round(v))}</text>`});
s+=`<line x1="${L}" x2="${W-R}" y1="${Y(0)}" y2="${Y(0)}" stroke="var(--axis)" stroke-width="1.5"/>`;
const step=W<600?4:2;xs.forEach(n=>{if((n-1)%step===0||xs.length<7)s+=`<text x="${X(n)}" y="${H-10}" text-anchor="middle">R${n}</text>`});
s+=`<polyline fill="none" stroke="var(--line)" stroke-width="2" points="${pts.map(p=>X(p[0])+','+Y(p[1])).join(' ')}"/>`;
s+=`<line id="cross" y1="${T}" y2="${H-B}" stroke="var(--axis)" style="display:none"/><circle id="dot" r="4" fill="var(--line)" stroke="var(--surface)" stroke-width="2" style="display:none"/><rect x="${L}" y="${T}" width="${W-L-R}" height="${H-T-B}" fill="transparent" id="hit"/></svg>`;
$('line').innerHTML=s;const svg=$('line').querySelector('svg');$('hit').onmousemove=e=>{const r=svg.getBoundingClientRect(),px=(e.clientX-r.left)*W/r.width;let best=pts[0];pts.forEach(p=>{if(Math.abs(X(p[0])-px)<Math.abs(X(best[0])-px))best=p});
const c=$('cross'),d=$('dot');c.setAttribute('x1',X(best[0]));c.setAttribute('x2',X(best[0]));c.style.display='';d.setAttribute('cx',X(best[0]));d.setAttribute('cy',Y(best[1]));d.style.display='';const prev=pts[pts.indexOf(best)-1];
show(e,`<b>${esc(a.policy)}</b> · R${best[0]} ${y}<br>Cumulative ${sg(best[1])}<br>This round ${sg(Math.round((best[1]-(prev?prev[1]:0))*10)/10)}`)};$('hit').onmouseleave=()=>{hide();$('cross').style.display='none';$('dot').style.display='none'}}
function table(){const list=sorted(visible());const n=(v,p)=>v==null?'—':v.toFixed(p);
$('table').innerHTML=`<thead><tr><th>Phase</th><th>Arm</th><th>Role</th><th class="n">2024</th><th class="n">2025</th><th class="n">2026</th><th class="n">Δ 2026</th><th class="n">Driver MAE</th><th class="n">Spearman</th><th class="n">Top-5</th><th class="n">Constructor MAE</th><th class="n">Regret</th><th>What changed</th></tr></thead><tbody>`+
list.map(a=>`<tr data-k="${esc(a.key)}" class="${a.key===selected?'sel':''}"><td>${esc(a.phase)}</td><td><b>${esc(a.policy)}</b></td><td><span class="tag">${esc(a.role)}${a.eligible?' ✓':''}</span></td><td class="n">${fmt(a['2024'])}</td><td class="n">${fmt(a['2025'])}</td><td class="n"><b>${fmt(a['2026'])}</b></td><td class="n">${sg(a.d2026)}</td><td class="n">${n(a.driver_mae,2)}</td><td class="n">${n(a.driver_spearman,3)}</td><td class="n">${n(a.driver_topk,3)}</td><td class="n">${n(a.constructor_mae,2)}</td><td class="n">${n(a.regret,1)}</td><td>${esc(a.description)}</td></tr>`).join('')+'</tbody>';
$('table').querySelectorAll('tbody tr').forEach(tr=>tr.onclick=()=>{selected=tr.dataset.k;draw();$('lineTitle').scrollIntoView({block:'center'})})}
$('notes').innerHTML=D.notes.map(t=>`<li>${esc(t)}</li>`).join('');
function draw(){kpis();bars();line();table()}['phase','roles','sort','season'].forEach(id=>$(id).onchange=draw);addEventListener('resize',draw);draw();
</script></body></html>"""

NOTES = [
    "No challenger passed the pre-registered rule: beat 5,711 in 2026 without losing 2024 or 2025 points.",
    "ridge_rank scored 5,885 in 2026 but lost 92 (2024) and 194 (2025); +134 of its +174 came from weekends where chip timing differed, and its same-state lineup-only gain was +6.",
    "Uncertainty: ridge_rank's 2026 gain has a round-bootstrap 95% interval of -152 to +554 (approximate; rounds are path-dependent).",
    "Better MAE did not mean more points: ridge has the best driver MAE (10.72) and lost 85.",
    "Extending the opening value tilt mostly shifted the Japan Wildcard; budget-growth terms lowered team value.",
    "Uncertainty reserves hoarded chips (Limitless/Triple Boost to rounds 17-21, Autopilot unused) and lost 68-350.",
    "Final Fix: on the 5,711 path in 2026 it was legal on 17 weekends; the best deadline-time expected gain was 9.6 against a threshold of 17 and all proposals sum to -214 in hindsight.",
    "Prices and active flags come from reconstructed markets. The original replay uses last active prices for inactive holdings. The 2026 F1 Fantasy FAQ confirms temporary Final Fix and separate 2× and 3× drivers.",
    "Repeated use of the same three seasons and many arms means any in-sample gain needs a prospective test.",
]


def run(out):
    out.mkdir(parents=True, exist_ok=True)
    arms, curves = collect()
    write_tables(arms, out)
    data = json.dumps(dict(arms=arms, curves=curves, notes=NOTES), allow_nan=False)
    (out / "dashboard.html").write_text(PAGE.replace("DATA", data.replace("<", r"\u003c")), encoding="utf8")
    print(f"{len(arms)} arms; best 2026 {max(arms, key=lambda a: a['2026'])['policy']}; "
          f"eligible {sum(a['eligible'] for a in arms)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?", default=Path("outputs/phase4-final"))
    run(parser.parse_args().output)
