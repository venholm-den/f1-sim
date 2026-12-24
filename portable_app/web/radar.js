// Circuit Radar: the weekend overview drawn on the circuit itself.
// The track outline comes from the archive (or the bundled open outline), the
// radar cells from where places changed hands in past races here, and every
// number from the saved run, the weekend briefing, the Fantasy comparison and
// the championship odds. Panels are placed in whatever free space the circuit
// leaves, so each weekend lays itself out differently.

const radar = {data:null, key:'', request:0, teams:null, error:'', resizeTimer:null};
const RADAR_RES = 4;          // occupancy grid, px
const RADAR_TRACK_W = 20;     // drawn track width, px
const RADAR_CLEAR = 52;       // keep panels this far from the centre line, px

function radarPct(value, digits=0) {
  if (!finite(value)) return '—';
  const n=Number(value)*100;
  return n>0 && n<0.5 ? '<1%' : `${n.toFixed(digits)}%`;
}

// ---------------------------------------------------------------- geometry
function radarRotate(points, angle) {
  const c=Math.cos(angle), s=Math.sin(angle);
  return points.map(([x,y])=>[x*c-y*s, x*s+y*c]);
}

// Fit the outline into a box, trying rotations for the largest scale.
function radarFit(outline, box, factor=1) {
  const raw=outline.map(p=>[Number(p.x), -Number(p.y)]);
  let best=null;
  for (let deg=0; deg<180; deg+=3) {
    const pts=radarRotate(raw, deg*Math.PI/180);
    const xs=pts.map(p=>p[0]), ys=pts.map(p=>p[1]);
    const w=Math.max(...xs)-Math.min(...xs), h=Math.max(...ys)-Math.min(...ys);
    const scale=Math.min((box.w-40)/w, (box.h-40)/h);
    if (!best || scale>best.scale) best={scale, pts, minX:Math.min(...xs), minY:Math.min(...ys), w, h};
  }
  const scale=best.scale*factor;
  const ox=box.x+(box.w-best.w*scale)/2, oy=box.y+(box.h-best.h*scale)/2;
  return {scale, points:best.pts.map(([x,y])=>[ox+(x-best.minX)*scale, oy+(y-best.minY)*scale])};
}

// Point at a fraction of the lap, by distance along the outline.
function radarAt(points, fraction) {
  const n=points.length, seg=[0];
  for (let i=1;i<=n;i++){const a=points[i-1], b=points[i%n];seg.push(seg[i-1]+Math.hypot(b[0]-a[0],b[1]-a[1]));}
  const target=((fraction%1)+1)%1*seg[n];
  let i=1; while (i<n && seg[i]<target) i++;
  const a=points[i-1], b=points[i%n], t=(target-seg[i-1])/((seg[i]-seg[i-1])||1);
  return [a[0]+(b[0]-a[0])*t, a[1]+(b[1]-a[1])*t];
}

// Free-space grid: 1 where the track (plus clearance) or a placed panel is.
function radarMask(points, width, height, clear=RADAR_CLEAR) {
  const cols=Math.ceil(width/RADAR_RES), rows=Math.ceil(height/RADAR_RES);
  const canvas=document.createElement('canvas'); canvas.width=cols; canvas.height=rows;
  const ctx=canvas.getContext('2d');
  ctx.lineWidth=clear*2/RADAR_RES; ctx.lineJoin='round'; ctx.lineCap='round'; ctx.strokeStyle='#000';
  ctx.beginPath(); points.forEach(([x,y],i)=>i?ctx.lineTo(x/RADAR_RES,y/RADAR_RES):ctx.moveTo(x/RADAR_RES,y/RADAR_RES)); ctx.closePath(); ctx.stroke();
  const pixels=ctx.getImageData(0,0,cols,rows).data, grid=new Uint8Array(cols*rows);
  for (let i=0;i<grid.length;i++) grid[i]=pixels[i*4+3]>0?1:0;
  return {cols, rows, grid};
}

function radarReserve({cols, rows, grid}, at, el) {
  const x1=Math.min(cols, Math.ceil((at.x+el.offsetWidth)/RADAR_RES)+2), y1=Math.min(rows, Math.ceil((at.y+el.offsetHeight)/RADAR_RES)+2);
  for (let y=Math.max(0, Math.floor(at.y/RADAR_RES)); y<y1; y++) grid.fill(1, y*cols+Math.max(0, Math.floor(at.x/RADAR_RES)), y*cols+x1);
}

function radarPlace(mask, w, h, anchor, bounds) {
  const {cols, rows, grid}=mask, pw=Math.ceil(w/RADAR_RES)+2, ph=Math.ceil(h/RADAR_RES)+2;
  const sum=new Int32Array((cols+1)*(rows+1));
  for (let y=0;y<rows;y++) for (let x=0;x<cols;x++)
    sum[(y+1)*(cols+1)+x+1]=grid[y*cols+x]+sum[y*(cols+1)+x+1]+sum[(y+1)*(cols+1)+x]-sum[y*(cols+1)+x];
  const x0=Math.floor(bounds.x/RADAR_RES), y0=Math.floor(bounds.y/RADAR_RES);
  const x1=Math.floor((bounds.x+bounds.w)/RADAR_RES)-pw, y1=Math.floor((bounds.y+bounds.h)/RADAR_RES)-ph;
  let best=null;
  for (let y=y0;y<=y1;y+=2) for (let x=x0;x<=x1;x+=2) {
    const s=sum[(y+ph)*(cols+1)+x+pw]-sum[y*(cols+1)+x+pw]-sum[(y+ph)*(cols+1)+x]+sum[y*(cols+1)+x];
    if (s) continue;
    const d=((x+pw/2)*RADAR_RES-anchor[0])**2+((y+ph/2)*RADAR_RES-anchor[1])**2;
    if (!best || d<best.d) best={d, x, y};
  }
  if (!best) return null;
  for (let y=best.y;y<best.y+ph;y++) for (let x=best.x;x<best.x+pw;x++) grid[y*cols+x]=1;
  return {x:(best.x+1)*RADAR_RES, y:(best.y+1)*RADAR_RES};
}

// ---------------------------------------------------------------- pieces
function radarRows() {
  const rows=(state.outputs.summaryTable?.rows || []).filter(r=>finite(r.podium_chance));
  const ranges=new Map((state.outputs.finishRanges || []).map(r=>[r.driver, r]));
  return rows.map(r=>({...r, range:ranges.get(r.Driver)}))
    .sort((a,b)=>Number(b.podium_chance)-Number(a.podium_chance) || Number(b.win_chance)-Number(a.win_chance));
}

function radarMovers() {
  const moves=(radar.data?.movement || []).filter(m=>m.swing!=null);
  return moves.length ? moves[moves.length-1] : null;
}

function radarTower(compact) {
  const rows=radarRows(), shown=rows.slice(0, compact?6:10), first=radarMovers();
  const delta=new Map((first?.movers || []).map(m=>[m.driver, m.delta]));
  if (!rows.length) return `<header class="rp-head"><span>Podium outlook</span></header><div class="rp-empty">Run or load a forecast to see who is likely on the podium.</div>`;
  const label=savedRunLabel();
  const body=shown.map((r,i)=>{
    const pod=Number(r.podium_chance)*100, move=delta.get(r.Driver);
    const arrow=move==null?'':move>0?'<b class="up" aria-label="up">▲</b>':'<b class="down" aria-label="down">▼</b>';
    const dnf=Number(r.dnf_chance);
    const range=r.range?`P${Math.round(r.range.p25)}–${Math.round(r.range.p75)}`:'—';
    return `<tr${i===0?' class="lead"':''}><th scope="row" data-driver="${escapeHtml(r.Driver)}">${escapeHtml(r.Driver)}</th>
      <td class="pod"><b>${pod<0.5&&pod>0?'<1':Math.round(pod)}%</b><span class="rp-bar"><i style="width:${Math.min(100,pod).toFixed(1)}%"></i></span></td>
      <td>${radarPct(r.win_chance)} ${arrow}</td><td${dnf>=.1?' class="warn"':''}>${radarPct(dnf)}</td><td>${range}</td></tr>`;
  }).join('');
  const rest=rows.length-shown.length;
  const risk=state.outputs.details?.risk || {};
  return `<header class="rp-head"><span>Podium outlook · on the straight</span><span class="rp-meta">${escapeHtml(label.session || '')}</span></header>
    <table class="rp-table"><thead><tr><th>Drv</th><th>Podium chance</th><th>Win</th><th>DNF</th><th>Middle half</th></tr></thead><tbody>${body}</tbody></table>
    ${rest>0?`<p class="rp-note">+${rest} more · <button type="button" class="rp-link" data-open-view="dashboard">full results</button></p>`:''}
    ${finite(risk.red_flag_chance)?`<p class="rp-note">Red flag ${radarPct(risk.red_flag_chance)} · mean DNF ${radarPct(risk.dnf_chance)}</p>`:''}`;
}

function radarDock() {
  const teams=radar.teams?.teams || [];
  const head=`<header class="rp-head rp-signal"><span>Fantasy dock · before lock</span><span class="rp-meta">${escapeHtml(radar.teams?.weekend?.event ? 'T1 T2 T3' : '')}</span></header>`;
  if (!teams.length) return head+`<div class="rp-empty">${escapeHtml(radar.teams?.message || (radar.teams ? 'Waiting for the next official Fantasy deadline.' : 'Comparing saved teams…'))}</div>`;
  return head+teams.map(team=>{
    const view=teamColumnView(team);
    const gain=view.gain==null?'':`<b class="rp-gain">${escapeHtml(signedPoints(view.gain))}</b>`;
    const sub=[view.chance==null?'':`${outcomePercent(view.chance)} to beat Keep`, view.range?`P10 ${signedPoints(view.range[0])} · P90 ${signedPoints(view.range[1])}`:'',
      view.saved?`bank $${Number(view.bank||0).toFixed(1)}m · ${view.free ?? '—'} free`:''].filter(Boolean).join(' · ');
    return `<div class="rp-team${view.saved?'':' empty'}"><div class="rp-team-top"><span class="rp-slot">${escapeHtml(view.slot)}</span><strong>${escapeHtml(view.headline)}</strong>${gain}</div>
      ${sub?`<p class="rp-sub">${escapeHtml(sub)}</p>`:''}${view.note?`<p class="rp-sub">${escapeHtml(view.note)}</p>`:''}
      <div class="rp-actions"><button type="button" class="rp-btn${view.saved&&view.suggestedName&&view.suggestedName!=='Keep'?' signal':''}" data-radar-decide="${escapeHtml(view.slot)}">Review &amp; save</button><button type="button" class="rp-btn" data-radar-edit="${escapeHtml(view.slot)}">Edit</button></div></div>`;
  }).join('');
}

function radarCellText(spot, index) {
  const name=`Hotspot ${'ABC'[index]}`;
  const archive=radar.data?.hotspots?.source==='archive';
  if (archive) return {name, share:`${Math.round(spot.share*100)}%`,
    note:`${spot.passes} of ${radar.data.hotspots.passes} passes${spot.lapOneShare?` · ${Math.round(spot.lapOneShare*100)}% on lap 1`:''}`};
  return {name, share:'', note:'end of a long straight'};
}

function radarSessionIcon(swing, kind) {
  const sun='<circle cx="17" cy="17" r="7" fill="var(--rd-sun)"/><g stroke="var(--rd-sun-ray)" stroke-width="2.5" stroke-linecap="round"><line x1="17" y1="2" x2="17" y2="6"/><line x1="17" y1="28" x2="17" y2="32"/><line x1="2" y1="17" x2="6" y2="17"/><line x1="28" y1="17" x2="32" y2="17"/></g>';
  const cloud=fill=>`<path d="M8 24 Q4 24 4 20 Q4 16 9 16 Q10 10 17 10 Q24 10 25 16 Q31 16 31 20 Q31 24 27 24 Z" fill="${fill}"/>`;
  const rain='<g stroke="var(--rd-rain)" stroke-width="2.5" stroke-linecap="round"><line x1="12" y1="27" x2="10" y2="32"/><line x1="18" y1="27" x2="16" y2="32"/><line x1="24" y1="27" x2="22" y2="32"/></g>';
  const bolt='<path d="M16 25 L13 32 M21 25 L18 32" stroke="var(--rd-signal)" stroke-width="2.5" stroke-linecap="round"/>';
  let body;
  if (kind==='wet') body=cloud('var(--rd-cloud-dark)')+rain;
  else if (swing==null) body=cloud('var(--rd-cloud-light)');
  else if (swing<2) body=sun;
  else if (swing<5) body='<circle cx="11" cy="12" r="6" fill="var(--rd-sun)"/>'+cloud('var(--rd-cloud)');
  else if (swing<10) body=cloud('var(--rd-cloud)');
  else body=cloud('var(--rd-cloud-dark)')+bolt;
  return `<svg width="34" height="34" viewBox="0 0 34 34" aria-hidden="true">${body}</svg>`;
}

function radarOutlook() {
  const sessions=hub.schedule?.sessions || [];
  const moves=new Map((radar.data?.movement || []).map(m=>[m.session, m]));
  const sprint=sessions.some(s=>s.code==='S');
  const lock=sprint?'S':'Q';
  const now=Date.now();
  const next=sessions.find(s=>Date.parse(s.start_utc)>now);
  const weather=state.outputs.details?.raceWeather?.scenarios?.[0];
  const tiles=sessions.map(s=>{
    const done=Date.parse(s.start_utc)<=now, move=moves.get(s.code);
    let note;
    if (s.code==='R') note=weather?`Wet hours ${radarPct(weather.wet_hour_frequency)} in the race window.`:'Race weather appears once fetched in Race setup.';
    else if (move?.swing!=null) note=`Forecast moved ${move.swing.toFixed(1)} pts${move.movers?.[0]?` · ${move.movers[0].driver} ${move.movers[0].delta>0?'+':''}${move.movers[0].delta}`:''}.`;
    else if (move) note='First frozen forecast of the weekend.';
    else note=done?'No frozen forecast after this session.':'Upcoming.';
    const wet=s.code==='R' && weather && Number(weather.wet_hour_frequency)>=.3;
    const cls=['ro-tile', done?'done':'', s===next?'next':'', s.code===lock?'lock':''].filter(Boolean).join(' ');
    return `<div class="${cls}">${s===next?'<span class="ro-now">NEXT</span>':''}${radarSessionIcon(move?.swing, wet?'wet':'')}
      <div><div class="ro-name">${escapeHtml(s.code==='R'?'RACE':s.code==='Q'?'QUALI':s.code)} ${s.code===lock?'<span class="ro-lock">LOCK</span>':`<span class="ro-time">${escapeHtml(s.uk_date.split(' ')[0] || '')} ${escapeHtml(s.uk_time.split(' ')[0] || '')}</span>`}</div>
      <p>${escapeHtml(note)}</p></div></div>`;
  }).join('');
  const legend=`<div class="ro-legend"><span class="ro-legend-title">Radar · where places change</span><span class="ro-ramp"><i></i><i></i><i></i><i></i></span><span class="ro-legend-labels"><span>calm</span><span>some</span><span>active</span><span>decisive</span></span></div>`;
  return `<div class="ro-title"><strong>WEEKEND OUTLOOK</strong><p>Icon = how much the forecast moved after each session</p></div>${tiles || '<div class="ro-tile"><p>Session times appear once the weekend briefing has run for this Grand Prix.</p></div>'}${legend}`;
}

function radarLeft() {
  const risk=state.outputs.details?.risk || {}, profile=radar.data?.profile || {};
  const sc=finite(risk.safety_car_chance)?risk.safety_car_chance:profile.safetyCar;
  const scSource=finite(risk.safety_car_chance)?'in the simulated races':'circuit profile';
  const weather=state.outputs.details?.raceWeather?.scenarios?.[0];
  const hs=radar.data?.hotspots || {};
  return `<div class="rr-card signal"><span class="rr-label">Safety car</span><strong class="rr-big">${radarPct(sc)}</strong><p>chance of at least one, ${scSource}. Dashed orange tick on the map is the SC line.</p></div>
    <div class="rr-card"><span class="rr-label">Rain · race window</span><strong class="rr-mid">${weather?radarPct(weather.wet_hour_frequency):'—'}</strong><p>${weather?'wet-hour frequency in the ensemble':'Fetch race weather in Race setup.'}</p></div>
    <div class="rr-card"><span class="rr-label">Overtaking</span><strong class="rr-mid">${finite(profile.overtaking)?Number(profile.overtaking).toFixed(2):'—'}</strong><p>difficulty, 0 easy to 1 very hard${profile.status==='generic_uncalibrated'?' (generic default)':''}.</p></div>
    <div class="rr-card"><span class="rr-label">How the radar is drawn</span><p>${escapeHtml(hs.message || 'Loading circuit…')}</p><p class="rr-small">${escapeHtml(radar.data?.outlineNote || '')}</p></div>`;
}

function radarRight() {
  const rows=radarRows(), risk=state.outputs.details?.risk || {}, profile=radar.data?.profile || {};
  const warnings=[];
  const sc=finite(risk.safety_car_chance)?Number(risk.safety_car_chance):Number(profile.safetyCar);
  if (Number.isFinite(sc)) warnings.push([sc>=.5?'RED':'AMBER', `Safety car ${radarPct(sc)}`, sc>=.5?'More likely than not.':'Possible; plan for one.']);
  rows.filter(r=>Number(r.dnf_chance)>=.1).sort((a,b)=>b.dnf_chance-a.dnf_chance).slice(0,2)
    .forEach(r=>warnings.push(['AMBER', `${r.Driver} DNF ${radarPct(r.dnf_chance)}`, 'Highest retirement risks.']));
  const weather=state.outputs.details?.raceWeather?.scenarios?.[0];
  if (weather && Number(weather.wet_hour_frequency)>=.3) warnings.push(['AMBER', `Rain ${radarPct(weather.wet_hour_frequency)}`, 'Wet hours in the race window.']);
  const last=radarMovers();
  const title=(championship.data?.drivers || []).filter(r=>r.active!==false && !r.eliminated).slice(0,4);
  return `<div class="rr-card"><header class="rp-head"><span>Storm warnings</span></header>${warnings.length?warnings.map(([level,a,b])=>`<div class="rr-warn"><span class="rr-level ${level==='RED'?'red':'amber'}">${level}</span> <b>${escapeHtml(a)}</b><p>${escapeHtml(b)}</p></div>`).join(''):'<p class="rr-pad">No warnings in the saved run.</p>'}</div>
    <div class="rr-card"><header class="rp-head"><span>Front since ${escapeHtml(last ? 'last session' : 'FP1')}</span></header>${last?.movers?.length?last.movers.map(m=>`<div class="rr-row"><span>${escapeHtml(m.driver)} win</span><b class="${m.delta>0?'up':'down'}">${m.delta>0?'+':''}${m.delta}</b></div>`).join(''):'<p class="rr-pad">Needs two frozen forecasts this weekend.</p>'}</div>
    <div class="rr-card dark"><span class="rr-label">Title climate</span><div class="rr-grid">${title.length?title.map(r=>`<div><strong>${escapeHtml(formatCell('title_chance',titleShare(r)))}</strong><span>${escapeHtml(r.name)}</span></div>`).join(''):`<p>${escapeHtml(hub.championshipError || 'Simulating the season…')}</p>`}</div></div>
    <div class="rr-card"><span class="rr-label">Circuit</span><strong class="rr-mid">${finite(profile.lengthKm)?`${Number(profile.lengthKm).toFixed(3)} km`:'—'}</strong><p>${finite(profile.laps)?`${Math.round(profile.laps)} laps`:''}${profile.circuit?` · ${escapeHtml(profile.circuit)}`:''}</p></div>`;
}

// ---------------------------------------------------------------- stage
function radarStage() {
  const stage=$('radarStage');
  if (!stage) return;
  const outline=radar.data?.outline || [];
  // Fill the window below the outlook strip; the main area scrolls if the window is tiny.
  const top=stage.getBoundingClientRect().top;
  stage.style.height=`${Math.max(560, window.innerHeight-top-24)}px`;
  const W=stage.clientWidth, H=stage.clientHeight;
  const tower=$('radarTower'), dock=$('radarDock'), cell=$('radarCell');
  tower.innerHTML=radarTower(false); dock.innerHTML=radarDock();
  if (!outline.length || W<200 || H<200) {
    $('radarTrack').innerHTML='';
    stage.classList.add('no-track');
    stage.querySelectorAll('.rp-callout').forEach(el=>el.remove());
    cell.hidden=true;
    const message=radar.error || (radar.data ? 'No circuit outline for this race yet. Download it with telemetry in Historical data.' : 'Loading the circuit…');
    $('radarTrack').innerHTML=`<text x="${W/2}" y="${H/2}" text-anchor="middle" class="rt-empty">${escapeHtml(message)}</text>`;
    return;
  }
  stage.classList.remove('no-track');
  const spots=(radar.data.hotspots?.hotspots || []).slice(0,3);
  const full={x:0, y:0, w:W, h:H};
  const boxes=[full, {x:W*.36,y:0,w:W*.64,h:H}, {x:0,y:0,w:W*.64,h:H}, {x:0,y:H*.4,w:W,h:H*.6}, {x:0,y:0,w:W,h:H*.6}];
  cell.hidden=!spots.length;
  let chosen=null;
  for (const box of boxes) {
    for (const factor of [1,.9,.8,.7,.6,.5,.42]) {
      for (const compact of [false,true]) {
        const fit=radarFit(outline, box, factor);
        if (chosen && fit.scale<=chosen.fit.scale) continue;
        tower.innerHTML=radarTower(compact);
        const size=el=>[el.offsetWidth, el.offsetHeight];
        const mask=radarMask(fit.points, W, H);
        const t=radarPlace(mask, ...size(tower), radarAt(fit.points, 0), full);
        if (!t) continue;
        const d=radarPlace(mask, ...size(dock), radarAt(fit.points, .4), full);
        if (!d) continue;
        let c=null;
        if (spots.length) {
          const first=radarCellText(spots[0],0);
          cell.innerHTML=`<header class="rp-head rp-red"><span>Decisive cell</span><span class="rp-meta">${first.share}</span></header><div class="rp-cell-body"><b>${first.name}</b><p>${escapeHtml(first.note)}</p></div>`;
          c=radarPlace(mask, ...size(cell), radarAt(fit.points, spots[0].fraction), full);
          if (!c) continue;
        }
        chosen={fit, compact, t, d, c};
        break;
      }
      if (chosen) break;
    }
  }
  if (!chosen) { // Too small for every panel: draw the track and stack panels where they fit.
    const fit=radarFit(outline, {x:W*.3,y:0,w:W*.4,h:H}, 1);
    tower.innerHTML=radarTower(true);
    chosen={fit, compact:true, t:{x:8,y:8}, d:{x:W-dock.offsetWidth-8,y:8}, c:spots.length?{x:8,y:H-cell.offsetHeight-8}:null};
  }
  const {fit, t, d, c}=chosen;
  tower.innerHTML=radarTower(chosen.compact);
  Object.assign(tower.style,{left:`${t.x}px`,top:`${t.y}px`});
  Object.assign(dock.style,{left:`${d.x}px`,top:`${d.y}px`});
  if (c) Object.assign(cell.style,{left:`${c.x}px`,top:`${c.y}px`});
  // Callouts for the other hotspots are small, so they may sit closer to the track than the panels.
  const mask=radarMask(fit.points, W, H, 24);
  radarReserve(mask, t, tower); radarReserve(mask, d, dock); if (c) radarReserve(mask, c, cell);
  stage.querySelectorAll('.rp-callout').forEach(el=>el.remove());
  const callouts=[];
  spots.slice(1).forEach((spot,i)=>{
    const text=radarCellText(spot,i+1), el=document.createElement('div');
    el.className='rp-callout';
    el.innerHTML=`<div><b>${text.name}</b>${text.share?`<strong>${text.share}</strong>`:''}</div><p>${escapeHtml(text.note)}</p>`;
    stage.appendChild(el);
    const at=radarAt(fit.points, spot.fraction), p=radarPlace(mask, el.offsetWidth, el.offsetHeight, at, full);
    if (!p) { el.remove(); return; }
    Object.assign(el.style,{left:`${p.x}px`,top:`${p.y}px`});
    callouts.push({el, at, box:{x:p.x,y:p.y,w:el.offsetWidth,h:el.offsetHeight}});
  });
  radarDrawTrack(fit.points, spots, W, H, [
    ...(c?[{at:radarAt(fit.points, spots[0].fraction), box:{x:c.x,y:c.y,w:cell.offsetWidth,h:cell.offsetHeight}}]:[]), ...callouts]);
}

function radarDrawTrack(points, spots, W, H, links) {
  const path='M'+points.map(([x,y])=>`${x.toFixed(1)} ${y.toFixed(1)}`).join('L')+'Z';
  const archive=radar.data.hotspots?.source==='archive';
  const ramp=['rc-red','rc-orange','rc-yellow'];
  const cells=spots.map((spot,i)=>{
    const [x,y]=radarAt(points, spot.fraction);
    const weight=archive ? spot.share : (spot.weight ?? .3);
    const r=Math.max(46, Math.min(150, 60+weight*260))*(i===0?1:.85);
    return `<circle cx="${x.toFixed(0)}" cy="${y.toFixed(0)}" r="${r.toFixed(0)}" fill="url(#${ramp[i]})"/><ellipse class="rt-isobar" cx="${x.toFixed(0)}" cy="${y.toFixed(0)}" rx="${(r*1.25).toFixed(0)}" ry="${(r*.95).toFixed(0)}"/>`;
  }).join('');
  // Start line at the first outline point, SC line near the end of the lap.
  const tick=(fraction, length)=>{
    const a=radarAt(points, fraction), b=radarAt(points, fraction+.004);
    const dx=b[0]-a[0], dy=b[1]-a[1], n=Math.hypot(dx,dy)||1, nx=-dy/n*length, ny=dx/n*length;
    return [a[0]+nx,a[1]+ny,a[0]-nx,a[1]-ny].map(v=>v.toFixed(1));
  };
  const [s1,s2,s3,s4]=tick(0,15), [c1,c2,c3,c4]=tick(.93,20);
  const lines=links.map(({at,box})=>{
    const x=Math.min(Math.max(at[0],box.x),box.x+box.w), y=Math.min(Math.max(at[1],box.y),box.y+box.h);
    return `<line class="rt-link" x1="${x.toFixed(0)}" y1="${y.toFixed(0)}" x2="${at[0].toFixed(0)}" y2="${at[1].toFixed(0)}"/><circle class="rt-pin" cx="${at[0].toFixed(0)}" cy="${at[1].toFixed(0)}" r="6"/>`;
  }).join('');
  $('radarTrack').setAttribute('viewBox',`0 0 ${W} ${H}`);
  $('radarTrack').innerHTML=`<defs>
    <radialGradient id="rc-red"><stop offset="0" stop-color="var(--rd-c4)" stop-opacity=".9"/><stop offset=".45" stop-color="var(--rd-c3)" stop-opacity=".65"/><stop offset=".75" stop-color="var(--rd-c2)" stop-opacity=".4"/><stop offset="1" stop-color="var(--rd-c1)" stop-opacity="0"/></radialGradient>
    <radialGradient id="rc-orange"><stop offset="0" stop-color="var(--rd-c3)" stop-opacity=".85"/><stop offset=".55" stop-color="var(--rd-c2)" stop-opacity=".5"/><stop offset="1" stop-color="var(--rd-c1)" stop-opacity="0"/></radialGradient>
    <radialGradient id="rc-yellow"><stop offset="0" stop-color="var(--rd-c2)" stop-opacity=".85"/><stop offset=".6" stop-color="var(--rd-c1)" stop-opacity=".4"/><stop offset="1" stop-color="var(--rd-c1)" stop-opacity="0"/></radialGradient></defs>
    ${cells}
    <path class="rt-track" d="${path}" stroke-width="${RADAR_TRACK_W}"/><path class="rt-centre" d="${path}"/>
    <line class="rt-start-a" x1="${s1}" y1="${s2}" x2="${s3}" y2="${s4}"/><line class="rt-start-b" x1="${s1}" y1="${s2}" x2="${s3}" y2="${s4}"/>
    <line class="rt-sc" x1="${c1}" y1="${c2}" x2="${c3}" y2="${c4}"/>
    ${lines}`;
}

function renderRadar() {
  if (!$('radar')) return;
  const label=savedRunLabel();
  $('radarEvent').textContent=`${label.year} ${label.event}`;
  $('radarOutlook').innerHTML=radarOutlook();
  $('radarLeft').innerHTML=radarLeft();
  $('radarRight').innerHTML=radarRight();
  radarStage();
}

async function refreshRadar() {
  const request=++radar.request, label=savedRunLabel(), key=`${label.year}|${label.event}`;
  const jobs=[];
  if (key!==radar.key && key!==radar.loading) {
    radar.data=null; radar.error=''; radar.key=null; radar.loading=key;
    const show=data=>{ if (radar.loading===key) { radar.data=data; renderRadar(); } };
    // The outline comes back quickly; reading past races for the hotspots can take half a minute.
    jobs.push(api().weekend_radar(label.year, label.event, true).then(async data=>{
      show(data);
      if (data.hotspots?.pending && radar.loading===key) show(await api().weekend_radar(label.year, label.event));
      if (radar.loading===key) { radar.key=key; radar.loading=null; }
    }).catch(error=>{
      if (radar.loading!==key) return;
      radar.loading=null; radar.error=String(error?.message||error).replace(/^Error:\s*/,''); renderRadar();
    }));
  }
  if (typeof api().fantasy_teams==='function') jobs.push(api().fantasy_teams().then(data=>{
    if (request!==radar.request) return; radar.teams=data; renderRadar();
  }, error=>{ if (request===radar.request) { radar.teams={teams:[], message:String(error?.message||error).replace(/^Error:\s*/,'')}; renderRadar(); } }));
  await Promise.all(jobs);
}

function radarOpenFantasy(slot, decide) {
  navigate('fantasy');
  const select=$('fantasyTeamSlot');
  if (select && select.value!==slot) { select.value=slot; select.dispatchEvent(new Event('change')); }
  if (typeof showFantasyPane==='function') showFantasyPane('week');
  const target=decide ? $('fantasyDecisionTable')?.closest('section, details') : $('fantasyMine');
  if (!decide && target) target.open=true;
  target?.scrollIntoView?.({behavior:'smooth', block:'start'});
}

function applyTheme(theme) {
  const value=theme==='dark'?'dark':'light';
  document.documentElement.dataset.theme=value;
  document.querySelectorAll('input[name="uiTheme"]').forEach(el=>{el.checked=el.value===value;});
  if (state.view==='hub' && radar.data) radarStage();
}

function initTheme() {
  Promise.resolve().then(()=>api().ui_theme()).then(applyTheme, ()=>applyTheme('light'));
  document.querySelectorAll('input[name="uiTheme"]').forEach(el=>el.addEventListener('change',()=>{
    if (!el.checked) return;
    applyTheme(el.value);
    safeAction(()=>api().set_ui_theme(el.value));
  }));
}

function initRadar() {
  if (radar.ready) return;
  radar.ready=true;
  initTheme();
  if (!$('radar')) return;
  $('radar').addEventListener('click', event=>{
    const decide=event.target.closest('[data-radar-decide]'), edit=event.target.closest('[data-radar-edit]');
    if (decide) radarOpenFantasy(decide.dataset.radarDecide, true);
    if (edit) radarOpenFantasy(edit.dataset.radarEdit, false);
    const open=event.target.closest('.rp-link[data-open-view]');
    if (open) navigate(open.dataset.openView);
  });
  window.addEventListener('resize', ()=>{
    clearTimeout(radar.resizeTimer);
    radar.resizeTimer=setTimeout(()=>{ if (state.view==='hub') radarStage(); }, 120);
  });
}

if (typeof module !== 'undefined' && module.exports) module.exports = { radarFit, radarAt, radarPct, radarSessionIcon };

// Browser mode boots from workbench.js before this file loads; pywebview boots later.
if (typeof state !== 'undefined' && state.booted) initRadar();
