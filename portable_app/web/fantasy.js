// Collected actual Fantasy scores are separate from the simulation's scoring model.
const fantasyArchive = {data:null, timer:null, request:0};
async function refreshFantasyArchive(year) {
  clearTimeout(fantasyArchive.timer);
  const request=++fantasyArchive.request;
  const data=await api().fantasy_state(year || $('fantasySeason').value || null);
  if(request!==fantasyArchive.request)return;
  fantasyArchive.data=data;
  setOptions($('fantasySeason'),data.supported_seasons,data.year);
  const selected=$('fantasyRound').value;
  $('fantasyRound').innerHTML=data.events.map(e=>`<option value="${e.round}">R${e.round} · ${escapeHtml(e.event)}</option>`).join('');
  if(data.events.some(e=>String(e.round)===selected))$('fantasyRound').value=selected;
  else if(data.events.length)$('fantasyRound').value=String(data.events.at(-1).round);
  const failures=Object.entries(data.attempts).filter(([,v])=>v.status==='error').map(([k])=>k);
  const last=data.market[0];
  $('fantasyArchiveStatus').textContent=data.progress.running ? 'Collecting public feeds…' :
    `${data.completed_weeks} completed weekends · ${data.total_rows.toLocaleString()} source records · ${data.seasons.join(', ') || 'No seasons downloaded'}${failures.length ? ' · Sources need retry: '+failures.join(', ') : ''}${data.errors.length ? ' · '+data.errors.join('; ') : ''}`;
  $('fantasyOpenArchive').title=data.archive;
  $('fantasyMarketContext').textContent=last ? `${last.season} ${last.event} · official feed quote captured ${new Date(last.captured_at).toLocaleString()} · ${last.points_status} points` : 'No official market captured yet. Refresh to download current public data.';
  $('fantasyRefresh').disabled=data.progress.running;
  $('fantasyBackfill').disabled=data.progress.running;
  renderFantasyArchive();
  const market=data.market.map(r=>({Asset:r.name || r.code,Type:r.asset_type,Price:r.price,'Season points':r.season_points}));
  renderTable('fantasyMarketTable',{columns:['Asset','Type','Price','Season points'],rows:market});
  if(state.view==='fantasy')fantasyArchive.timer=setTimeout(()=>safeAction(()=>refreshFantasyArchive()),data.progress.running?2000:15000);
}
function renderFantasyArchive() {
  const data=fantasyArchive.data;if(!data)return;
  const round=$('fantasyRound').value, kind=$('fantasyAssetType').value, source=$('fantasySource').value;
  const rows=data.rows.filter(r=>String(r.round)===round && (kind==='all'||r.asset_type===kind) && (source==='all'||r.source===source))
    .sort((a,b)=>(numeric(b.actual_points) ?? -Infinity)-(numeric(a.actual_points) ?? -Infinity));
  const display=rows.map(r=>({Asset:r.code,Type:r.asset_type,Team:r.team,Price:r.price,
    'Price change':r.price_change,'Actual points':r.actual_points,Status:r.points_status,
    Qualifying:r.qualifying_points,Sprint:r.sprint_points,Race:r.race_points,
    Source:r.source==='official'?'Official F1':'F1 Fantasy Tools',Captured:new Date(r.captured_at).toLocaleString()}));
  renderTable('fantasyActualTable',{columns:['Asset','Type','Team','Price','Price change','Actual points','Status','Qualifying','Sprint','Race','Source','Captured'],rows:display});
  $('fantasyRoundContext').textContent=rows.length ? `${data.year} · ${rows[0].event} · ${rows.length} source records. Source round prices are archived as reported; their timing is not assumed to be pre-race.` : 'No records for this selection. Download this season or change the source filter.';
}
async function collectFantasyArchive(allYears=false) {
  const years=allYears ? fantasyArchive.data.supported_seasons : [Number($('fantasySeason').value)];
  await api().fantasy_refresh(years);
  await refreshFantasyArchive();
}
function initFantasyArchive() {
  $('fantasySeason').addEventListener('change',()=>safeAction(()=>refreshFantasyArchive(Number($('fantasySeason').value))));
  ['fantasyRound','fantasyAssetType','fantasySource'].forEach(id=>$(id).addEventListener('change',renderFantasyArchive));
  $('fantasyRefresh').addEventListener('click',()=>safeAction(()=>collectFantasyArchive(false)));
  $('fantasyBackfill').addEventListener('click',()=>safeAction(()=>collectFantasyArchive(true)));
  $('fantasyOpenArchive').addEventListener('click',()=>safeAction(()=>api().fantasy_open()));
}
// Team picker: every legal team is scored by the backend; the page only keeps the lock choices.
const fantasyPicker = {choices:{}, pool:null, best:null, request:0};
function pickerSettings() { return {...readSettings(), output_dir: state.activeOutputDir || readSettings().output_dir}; }
function renderFantasyPool() {
  const pool=fantasyPicker.pool;
  if(!pool){$('fantasyPool').innerHTML='';return;}
  const best=new Set([...(fantasyPicker.best?.drivers || []),...(fantasyPicker.best?.constructors || [])].map(a=>a.code));
  const chip=a=>{const choice=fantasyPicker.choices[a.code]||'auto';
    return `<button type="button" class="picker-chip ${choice}${best.has(a.code)?' in-team':''}" data-asset="${escapeHtml(a.code)}" aria-pressed="${choice!=='auto'}" title="${choice==='locked'?'Locked in':choice==='out'?'Left out':'Picker decides'}${best.has(a.code)?' · in the best team':''}"><b>${escapeHtml(a.code)}</b><small>$${Number(a.price).toFixed(1)}m</small><span class="chip-points">${Number(a.points).toFixed(1)}</span></button>`;};
  $('fantasyPool').innerHTML=`<div class="picker-group"><span>Drivers</span>${pool.drivers.map(chip).join('')}</div><div class="picker-group"><span>Constructors</span>${pool.constructors.map(chip).join('')}</div>`;
}
function renderFantasyTeams(data, keepDefault) {
  const best=data.teams[0], pts=v=>Number(v).toFixed(1), money=v=>`$${Number(v).toFixed(1)}m`;
  const row=(a,kind)=>`<tr><td>${escapeHtml(a.code)}${a.boosted?'<span class="picker-boost-tag">2×</span>':''}</td><td>${kind}</td><td>${escapeHtml(a.team)}</td><td class="num">${money(a.price)}</td><td class="num">${pts(a.boosted?a.points*data.rules.boost_multiplier:a.points)}</td></tr>`;
  const range=best.range?`<div><small>Simulated range (P10 to P90)</small><strong>${pts(best.range.p10)} to ${pts(best.range.p90)}</strong></div>`:'';
  const stay=data.current, gain=stay?best.expected_points-stay.expected_points:0;
  const plan=stay?`<div><small>Transfers</small><strong>${best.transfers_in.length?`${escapeHtml(best.transfers_out.join(', '))} → ${escapeHtml(best.transfers_in.join(', '))}`:best.boost!==stay.boost?'Change boost only':'Keep your team'}</strong>${best.transfer_penalty?`<p class="footnote">Includes a ${pts(best.transfer_penalty)} transfer penalty.</p>`:''}</div>
    <div><small>Versus keeping your team</small><strong>${gain>=0?'+':''}${pts(gain)} pts</strong><p class="footnote">Your team as it stands: ${pts(stay.expected_points)} expected.</p></div>`:'';
  $('fantasyBestTeam').innerHTML=`<div class="table-wrap"><table><thead><tr><th>Asset</th><th>Type</th><th>Team</th><th class="num">Price</th><th class="num">Expected pts</th></tr></thead><tbody>${best.drivers.map(a=>row(a,'Driver')).join('')}${best.constructors.map(a=>row(a,'Constructor')).join('')}</tbody></table></div>
    <div class="picker-totals"><div><small>Expected points${stay?' after penalty':''}</small><strong>${pts(best.expected_points)}</strong></div>${plan}${range}<div><small>Cost / budget left</small><strong>${money(best.cost)} / ${money(best.budget_left)}</strong></div></div>`;
  const alternatives=data.teams.slice(1).map((t,i)=>({Rank:i+2,Drivers:t.drivers.map(a=>a.code+(a.boosted?' (2×)':'')).join(', '),Constructors:t.constructors.map(a=>a.code).join(', '),
    ...(stay?{Transfers:t.transfers_in.length?`${t.transfers_out.join(', ')} → ${t.transfers_in.join(', ')}`:'None'}:{}),
    'Team price':t.cost,'Expected points':t.expected_points,Behind:signedPoints(t.expected_points-best.expected_points)}));
  renderTable('fantasyAlternatives',{columns:['Rank','Drivers','Constructors',...(stay?['Transfers']:[]),'Team price','Expected points','Behind'],rows:alternatives},{sortable:false});
  renderFantasySummary(data, keepDefault);
}
function signedPoints(value) { const n=Number(value); return `${n>0?'+':n<0?'−':''}${Math.abs(n).toFixed(1)} pts`; }

// The answers above the picker, computed from the best team only.
function fantasyAnswers(data, keepDefault=false) {
  const best=data?.teams?.[0];
  if (!best) return [];
  const money=v=>`$${Number(v).toFixed(1)}m`, boosted=best.drivers.find(a=>a.boosted);
  const answers=[{label:keepDefault?'Highest projected lineup':'Best team', value:`${Number(best.expected_points).toFixed(1)} pts`, note:data.current ? 'expected, after transfer penalties' : `expected, within ${money(data.budget)}`}];
  if (best.range) answers.push({label:'Usual range', value:`${Math.round(best.range.p10)}–${Math.round(best.range.p90)}`, note:'P10 to P90 of simulated races'});
  if (boosted) answers.push({label:'Boost', value:`${boosted.code} 2×`, note:`${Number(boosted.points).toFixed(1)} pts doubled`});
  if (data.current) answers.push({label:'Versus your team', value:signedPoints(best.expected_points-data.current.expected_points), note:best.transfers_in.length ? `${best.transfers_in.length} transfer${best.transfers_in.length===1?'':'s'}` : best.boost!==data.current.boost ? 'change boost only' : 'keep your team'});
  else answers.push({label:'Spend', value:money(best.cost), note:`${money(best.budget_left)} left`});
  return answers;
}

// Scatter positions in a 0..1 box: x is the P10–P90 spread (risk), y the expected points (reward).
// Without saved floors and ceilings, x falls back to price so the chart still shows value.
function riskRewardPoints(drivers, picked) {
  const usable=(drivers || []).filter(d=>Number.isFinite(Number(d.points)));
  if (usable.length<2) return {mode:'none', points:[]};
  const spread=usable.every(d=>Number.isFinite(Number(d.floor)) && Number.isFinite(Number(d.ceiling)));
  const xs=usable.map(d=>spread ? d.ceiling-d.floor : Number(d.price)), ys=usable.map(d=>Number(d.points));
  const scale=(v,lo,hi)=>hi===lo ? 0.5 : (v-lo)/(hi-lo);
  const [x0,x1,y0,y1]=[Math.min(...xs),Math.max(...xs),Math.min(...ys),Math.max(...ys)];
  return {mode:spread?'spread':'price', xRange:[x0,x1], yRange:[y0,y1], points:usable.map((d,i)=>({code:d.code, x:scale(xs[i],x0,x1), y:scale(ys[i],y0,y1), raw:[xs[i],ys[i]], picked:(picked || []).includes(d.code)}))};
}

function renderRiskReward(data) {
  const best=data.teams[0], picked=best ? best.drivers.map(a=>a.code) : [];
  const chart=riskRewardPoints(data.drivers, picked);
  if (!chart.points.length) { $('fantasyScatter').innerHTML='<div class="empty">Not enough priced drivers to compare.</div>'; return; }
  const W=560, H=320, L=44, R=24, T=14, B=40, px=x=>L+x*(W-L-R), py=y=>H-B-y*(H-T-B);
  const top=new Set([...chart.points].sort((a,b)=>b.raw[1]-a.raw[1]).slice(0,5).map(p=>p.code));
  const unit=chart.mode==='spread' ? 'pts' : '$m', xLabel=chart.mode==='spread' ? 'Spread of simulated scores, P10 to P90 (points)' : 'Price ($m)';
  const ticks=(lo,hi)=>[0,0.5,1].map(t=>({t, v:lo+(hi-lo)*t}));
  const grid=ticks(...chart.yRange).map(({t,v})=>`<line x1="${L}" x2="${W-R}" y1="${py(t)}" y2="${py(t)}"/><text x="${L-6}" y="${py(t)+4}" text-anchor="end">${v.toFixed(0)}</text>`).join('')
    +ticks(...chart.xRange).map(({t,v})=>`<text x="${px(t)}" y="${H-B+16}" text-anchor="middle">${v.toFixed(chart.mode==='spread'?0:1)}</text>`).join('');
  // Label the best team and the top five scorers, skipping any label that would overlap one already placed.
  const placed=[], label=p=>{
    if(!p.picked && !top.has(p.code))return '';
    const right=p.x>0.85, x=px(p.x)+(right?-9:9), y=py(p.y)+4;
    if(placed.some(([qx,qy])=>Math.abs(qx-x)<34 && Math.abs(qy-y)<13))return '';
    placed.push([x,y]);
    return `<text x="${x}" y="${y}" text-anchor="${right?'end':'start'}">${escapeHtml(p.code)}</text>`;
  };
  const ordered=[...chart.points].sort((a,b)=>b.picked-a.picked || b.raw[1]-a.raw[1]), labels=new Map(ordered.map(p=>[p.code,label(p)]));
  const dots=chart.points.sort((a,b)=>a.picked-b.picked).map(p=>`<g class="scatter-point${p.picked?' picked':''}" data-driver="${escapeHtml(p.code)}"><title>${escapeHtml(p.code)}: ${p.raw[1].toFixed(1)} expected pts, ${chart.mode==='spread'?'spread':'price'} ${p.raw[0].toFixed(1)} ${unit}</title><circle cx="${px(p.x)}" cy="${py(p.y)}" r="${p.picked?6:4.5}"/>${labels.get(p.code)}</g>`).join('');
  $('fantasyScatter').innerHTML=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Expected Fantasy points against ${xLabel.toLowerCase()} for ${chart.points.length} drivers"><g class="scatter-grid">${grid}</g>${dots}<text class="scatter-axis" x="${(L+W-R)/2}" y="${H-6}" text-anchor="middle">${xLabel}</text><text class="scatter-axis" transform="translate(12 ${(T+H-B)/2}) rotate(-90)" text-anchor="middle">Expected points</text></svg>`;
}

function renderFantasySummary(data, keepDefault) {
  const answers=fantasyAnswers(data,keepDefault), best=data.teams[0];
  $('fantasyAnswers').hidden=!answers.length;
  $('fantasyAnswers').innerHTML=answerTiles(answers);
  const budget=Number(best ? best.cost+best.budget_left : data.budget);
  $('fantasySpendFill').style.width=best && budget>0 ? `${Math.min(100,best.cost/budget*100)}%` : '0';
  $('fantasySpend').textContent=best ? `$${best.cost.toFixed(1)}m of $${budget.toFixed(1)}m` : 'No team yet';
  renderRiskReward(data);
}
function clearFantasyScenario(message) {
  fantasyPicker.request++;
  fantasyPicker.best=null;
  $('fantasyBestTeam').replaceChildren();
  $('fantasyAlternatives').replaceChildren();
  $('fantasyAnswers').hidden=true;
  $('fantasyScatter').innerHTML='<div class="empty">Pick a team to compare drivers.</div>';
  $('fantasySpend').textContent='No team yet';
  $('fantasySpendFill').style.width='0';
  $('fantasyPickStatus').textContent=message;
  renderFantasyPool();
}

async function pickFantasyTeam() {
  clearFantasyScenario('Scoring every legal team…');
  const request=fantasyPicker.request;
  const plan=fantasyPlan();
  let data;
  try { data=await api().fantasy_team(pickerSettings(), plan.budget, plan.boost, plan.include, plan.exclude,
    plan.current, plan.bank, plan.free_transfers, plan.held_boost); }
  catch(error) {
    if(request===fantasyPicker.request)clearFantasyScenario(String(error?.message||error).replace(/^Error:\s*/,''));
    return;
  }
  if(request!==fantasyPicker.request)return;
  fantasyPicker.pool={drivers:data.drivers,constructors:data.constructors};fantasyPicker.best=data.teams[0];
  renderFantasyPool();
  renderLineupPicker();
  renderFantasyTeams(data,data.current_event && sprintKeepDefault(startingTeam.weekend,data.current));
  const m=data.market;
  $('fantasyPickStatus').textContent=['Scenario only. Use the pre-lock comparison for a verified recommendation.',`Prices: official ${m.season} ${m.event} quote, captured ${new Date(m.captured_at).toLocaleString()}.`,...data.notes].join(' ');
}

function fantasyPlan() {
  const choices=Object.keys(fantasyPicker.choices);
  const current=$('fantasyCurrent').value.split(/[\s,]+/).map(code=>code.toUpperCase()).filter(Boolean);
  const boost=$('fantasyBoost').checked;
  return {
    current, boost, team_slot:$('fantasyTeamSlot').value, budget:current.length?null:numeric($('fantasyBudget').value),
    bank:numeric($('fantasyBank').value) ?? 0, free_transfers:numeric($('fantasyFree').value),
    include:choices.filter(code=>fantasyPicker.choices[code]==='locked'),
    exclude:choices.filter(code=>fantasyPicker.choices[code]==='out'),
    held_boost:boost && current.length ? $('fantasyHeldBoost').value.trim().toUpperCase() : '',
  };
}

const fantasyDecision={request:0, token:null, plan:null, saving:false, deadline:0, expiry:null};
const fantasyDate=new Intl.DateTimeFormat('en-GB',{
  day:'numeric',month:'short',hour:'2-digit',minute:'2-digit',timeZoneName:'short',
});
const decisionTime=value=>fantasyDate.format(new Date(value));
const optionalPoints=value=>value==null?'—':signedPoints(value);

function sprintKeepDefault(weekend, heldTeam) {
  return Boolean(weekend?.open && weekend.sprint && heldTeam);
}

function transferMoves(name, team, held) {
  if(name==='Keep')return 'Keep current assets';
  if(name==='Boost only')return 'Change boost only';
  if(!held)return team.assets.join(', ');
  if(!team.transfers_in.length)return 'No transfers';
  return `Out ${team.transfers_out.join(', ')} / In ${team.transfers_in.join(', ')}`;
}

const winPercent=new Intl.NumberFormat('en-GB',{style:'percent',maximumFractionDigits:1});
function outcomePercent(chance) {
  return chance==null?'Unavailable':chance>0 && chance<.001?'<0.1%':
    chance<1 && chance>.999?'>99.9%':winPercent.format(chance);
}

function keepCells(name, team, primary, comparison) {
  const gain=team.gain?.[primary], chance=comparison?.win_chances?.[name];
  return {'Expected gain vs Keep':name==='Keep'?'—':optionalPoints(gain),
    'Chance to beat Keep':name==='Keep'?'—':outcomePercent(chance)};
}

function transferRiskRows(lineups, comparison) {
  const outcomes=comparison?.outcomes || {};
  return Object.keys(lineups).filter(name=>name!=='Keep' && Object.hasOwn(outcomes,name)).map(name=>{
    const {loss,tie,win,p10,p90}=outcomes[name];
    const segments=[['loss','Lose',loss],['tie','Tie',tie],['win','Beat',win]].map(([kind,label,share])=>({
      kind,label,share,percentage:outcomePercent(share),
    }));
    return {name,segments,range:`${signedPoints(p10)} to ${signedPoints(p90)}`};
  });
}

function transferCriteria(data, name, {gainFloor, winFloor, requireSeeds}) {
  const gain=data.lineups[name]?.gain?.[data.primary_stage];
  const win=data.keep_comparison?.outcomes?.[name]?.win;
  const check=data.stability;
  const gains=check?.move_gains?.[name];
  const verified=check?.method==='independent_seeds' && Array.isArray(gains)
    && gains.length>=2 && gains.length===check.batches && gains.every(Number.isFinite);
  const detail=verified ? 'Independent gains ' + gains.map(signedPoints).join(', ')
    : 'Independent gains unavailable';
  let status='Meets criteria';
  if(!Number.isFinite(gainFloor) || gainFloor<0 || !Number.isFinite(winFloor) || winFloor<0 || winFloor>100)
    status='Check filter values';
  else if(!Number.isFinite(gain) || !Number.isFinite(win)) status='Comparison unavailable';
  else if(gain<=0 || gain<gainFloor) status='Insufficient net gain';
  else if(win*100+1e-10<winFloor) status='Below win threshold';
  else if(requireSeeds && !verified) status='Missing independent runs';
  else if(requireSeeds && gains.some(value=>value<=0)) status='Gain varies to zero or below';
  return {status,detail};
}

function renderTransferRisk(data) {
  const comparison=data.keep_comparison;
  const rows=transferRiskRows(data.lineups,comparison);
  $('fantasyTransferRisk').hidden=!rows.length;
  if(!rows.length)return;
  $('fantasyTransferRiskNote').textContent=`Each move is compared with Keep (your current lineup) in the same ${comparison.sample_size.toLocaleString('en-GB')} ${data.primary_stage} simulations, after boosts and transfer penalties. P10 and P90 are the 10th and 90th percentiles of the net points difference.`;
  const filters=$('fantasyRiskFilters');
  filters.oninput=()=>{
    const criteria={gainFloor:$('fantasyGainFloor').valueAsNumber,
      winFloor:$('fantasyWinFloor').valueAsNumber, requireSeeds:$('fantasyRequireSeeds').checked};
    $('fantasyTransferRiskRows').innerHTML=rows.map(({name,segments,range})=>{
      const {status,detail}=transferCriteria(data,name,criteria);
      return `
    <section class="fantasy-transfer-risk-row"><h3>${escapeHtml(name)}</h3>
      <div class="fantasy-transfer-risk-bar" aria-hidden="true">${segments.map(({kind,share})=>
        `<span data-outcome="${kind}" style="width:${share*100}%"></span>`).join('')}</div>
      <ul class="fantasy-transfer-risk-legend">${segments.map(({kind,label,percentage})=>
        `<li data-outcome="${kind}">${label} <strong>${escapeHtml(percentage)}</strong></li>`).join('')}</ul>
      <p class="footnote">P10 to P90 vs Keep <strong>${escapeHtml(range)}</strong></p>
      <p class="footnote">${escapeHtml(detail)}</p>
      <p><strong>${escapeHtml(status)}</strong></p>
    </section>`;
    }).join('');
  };
  filters.oninput();
}

function decisionRows(lineups, stages, primary, comparison) {
  const showKeep=Boolean(lineups.Keep) && comparison!==undefined;
  return Object.entries(lineups).map(([name, team])=>{
    const points=Object.fromEntries(stages.map(stage=>{
      const score=team.projected?.[stage], gain=team.gain?.[stage];
      const label=`${stage}${stage===primary?' · primary':''} net pts`;
      return [label,score==null?'—':gain!=null && name!=='Keep' && !(showKeep && stage===primary)
        ? `${score.toFixed(1)} (${signedPoints(gain)} vs keep)` : score.toFixed(1)];
    }));
    return {Lineup:name,'Assets or transfers':transferMoves(name,team,lineups.Keep),
      '2× driver':team.boost||'—','Budget left':team.bank_left==null?'—':`$${team.bank_left.toFixed(1)}m`,
      Penalty:team.transfer_penalty || 0,...points,...(showKeep?keepCells(name,team,primary,comparison):{})};
  });
}

function reviewRow(name, lineup, actual, held) {
  return {Lineup:name,'Assets or transfers':transferMoves(name,lineup,held),'2× driver':lineup.boost||'—',
    'Actual net pts':actual?.points ?? 'Awaiting official scores','Vs keep':optionalPoints(actual?.gain),
    'Transfer impact':optionalPoints(actual?.asset_delta),'Boost impact':optionalPoints(actual?.boost_delta),
    Penalty:lineup.transfer_penalty || 0};
}

const reviewColumns=['Lineup','Assets or transfers','2× driver','Actual net pts','Vs keep',
  'Transfer impact','Boost impact','Penalty'];

const fantasyEvidence={report:null, request:0};

function renderFantasyEvidenceRound() {
  const report=fantasyEvidence.report;
  if(!report)return;
  const week=report.weekends.find(row=>String(row.round)===$('fantasyEvidenceRound').value);
  if(!week)return;
  $('fantasyEvidenceCutoff').textContent=week.cutoff
    ? `${week.format} weekend · Decision cutoff ${decisionTime(week.cutoff)}`
    : `${week.format} weekend · Cutoff unavailable`;
  const inputs=$('fantasyEvidenceInputs');
  inputs.replaceChildren();
  const prices=week.quote_time ? `${decisionTime(week.quote_time)}${week.market_status==='stale'?' · refresh due':''}`
    : week.late_quote_time ? `First quote ${decisionTime(week.late_quote_time)} · after cutoff` : 'No quote by cutoff';
  const forecast=week.eligible_stages.length ? week.eligible_stages.join(', ')
    : week.late_stages.length ? `${week.late_stages.join(', ')} after cutoff` : 'No eligible forecast';
  const official={ready:'Complete',available:'Archived',partial:'Incomplete',missing:'Unavailable'};
  for(const [label,value] of [['Forecast at cutoff',forecast],['Market quote',prices],
    ['Official scores',official[week.results_status]||'Unavailable']]){
    const pair=document.createElement('div');
    const term=document.createElement('dt'), detail=document.createElement('dd');
    term.textContent=label;
    detail.textContent=value;
    pair.append(term,detail);
    inputs.append(pair);
  }
  const issues=$('fantasyEvidenceIssues');
  issues.replaceChildren();
  const reasons=week.issues.length ? week.issues : week.decisions.length ? []
    : ['No decision could be scored from the archived inputs.'];
  for(const reason of reasons){
    const item=document.createElement('li');
    item.textContent=reason;
    issues.append(item);
  }
  issues.hidden=!reasons.length;
  const decisions=week.decisions.flatMap(decision=>Object.entries(decision.lineups).map(([name,lineup])=>({
    Team:decision.slot||'Fresh draft',Selected:decision.selected_action?(name===decision.selected_action?'Yes':'No'):'—',...reviewRow(name,lineup,decision.scores[name],decision.lineups.Keep),
  })));
  $('fantasyEvidenceResults').hidden=!decisions.length;
  renderTable('fantasyEvidenceResults',{columns:['Team','Selected',...reviewColumns],rows:decisions},{sortable:false});
  const pairs=week.decisions.filter(decision=>decision.practice_comparison).map(decision=>{
    const pair=decision.practice_comparison;
    const change=pair.asset_changed ? (pair.boost_changed?'Lineup and boost':'Lineup')
      : pair.boost_changed?'Boost only':'Same picks';
    return {Team:decision.slot||'Fresh draft','FP2 net pts':pair.fp2.points,'FP3 net pts':pair.fp3.points,
      'FP3 gain':signedPoints(pair.net_delta),Change:change};
  });
  $('fantasyEvidencePractice').hidden=!pairs.length;
  if(pairs.length)renderTable('fantasyEvidencePracticeTable',{columns:Object.keys(pairs[0]),rows:pairs},{sortable:false});
}

async function loadFantasySeasonEvidence() {
  const request=++fantasyEvidence.request;
  const status=$('fantasyEvidenceStatus');
  status.textContent='Loading season scorecard…';
  try {
    const report=await api().fantasy_season_evidence();
    if(request!==fantasyEvidence.request)return;
    $('fantasyEvidenceContent').hidden=!report;
    fantasyEvidence.report=report;
    if(!report){
      status.textContent='Generate a season scorecard in the forecast workspace to review coverage here.';
      return;
    }
    status.textContent=`${report.year} season · ${report.cutoff_minutes} minutes before lock`;
    const totals=$('fantasyEvidenceTotals');
    totals.replaceChildren();
    for(const format of ['Standard','Sprint']){
      const weekends=report.weekends.filter(row=>row.format===format);
      const scored=weekends.filter(row=>row.decisions.length).length;
      const block=document.createElement('div');
      const figure=document.createElement('strong'), label=document.createElement('span');
      figure.textContent=`${scored} / ${weekends.length}`;
      label.textContent=`${format} weekends scored`;
      block.append(figure,label);
      totals.append(block);
    }
    const select=$('fantasyEvidenceRound');
    const previousSeason=select.dataset.season, previousRound=select.value;
    const weekends=[...report.weekends].sort((a,b)=>b.round-a.round);
    select.replaceChildren(...weekends.map(week=>new Option(
      `R${week.round}  ${week.event}${week.decisions.length?' · scored':''}`,week.round)));
    select.value=previousSeason===String(report.year) && weekends.some(week=>String(week.round)===previousRound)
      ? previousRound : (weekends.find(week=>week.decisions.length)||weekends[0]).round;
    select.dataset.season=String(report.year);
    renderFantasyEvidenceRound();
  } catch(error) {
    if(request!==fantasyEvidence.request)return;
    status.textContent=String(error?.message||error).replace(/^Error:\s*/,'');
    $('fantasyEvidenceContent').hidden=true;
  }
}

function renderFantasyReplay(record) {
  $('fantasyDecisionReplay').hidden=!record;
  if(!record)return;
  const decision=record.transfer_decision;
  const labels={fixed_grid:'Fixed grid',sampled_grid:'Sampled grid',practice_grid:'Practice grid'};
  $('fantasyReplayTitle').textContent=`Archived decision · ${record.year} ${record.event}`;
  $('fantasyReplayCutoff').textContent=`${record.stage} · Compared at ${decisionTime(record.decision_at)} · Team lock ${decisionTime(record.lock)} · Prices captured ${decisionTime(record.quote.captured_at)}`;
  const models=Object.keys(labels);
  const forecasts=decisionRows(decision.lineups,models,decision.primary).map(row=>
    Object.fromEntries(Object.entries(row).map(([key,value])=>{
      const model=models.find(name=>key.startsWith(name+' '));
      return [model?key.replace(model,labels[model]):key,value];
    })));
  renderTable('fantasyReplayForecast',{columns:Object.keys(forecasts[0]||{}),rows:forecasts},{sortable:false});
  const results=Object.entries(decision.lineups).map(([name,lineup])=>
    reviewRow(name,lineup,decision.actual[name],decision.lineups.Keep));
  for(const [key,label] of [['practice_grid','Practice grid picks'],['recent_form','Recent form'],['boxbox','BoxBox']]){
    const lineup=decision.references[key];
    if(lineup)results.push(reviewRow(label,lineup,decision.reference_actual[key],decision.lineups.Keep));
  }
  renderTable('fantasyReplayActual',{columns:reviewColumns,rows:results},{sortable:false});
}

function renderFantasyReadiness(data) {
  const readiness=data.readiness;
  const target=$('fantasyReadiness');
  target.replaceChildren();
  if(!readiness)return;
  const rows=[
    ['Deadline',readiness.deadline,{open:'Open',locked:'Locked',missing:'Waiting for official schedule'}],
    ['Scoring rules',readiness.rules,{verified:'Verified',pending:'Awaiting verification'}],
    ['Market prices',readiness.prices,{fresh:'Current',stale:'Refresh due',invalid:'Incomplete or invalid',missing:'Waiting for quote'}],
    ['Pre-lock forecast',readiness.forecast,{
      ready:{FIA:'FIA Sprint starting grid',SQ:'Sprint Qualifying classification · provisional Sprint grid'}[data.primary_stage]||data.primary_stage,
      fallback:data.weekend?.sprint?'FP1 estimate · waiting for Sprint Qualifying':'FP2 available · using it while waiting for FP3',
      waiting:'No eligible forecast',
    }],
    ['Starting team',readiness.team,{saved:'Saved',entered:'Entered · save starting team',draft:'Fresh draft'}],
  ];
  for(const [label,status,values] of rows){
    const pair=document.createElement('div');
    const term=document.createElement('dt');
    const detail=document.createElement('dd');
    term.textContent=label;
    detail.textContent=values[status];
    pair.append(term,detail);
    target.append(pair);
  }
}

function stabilityNote(check) {
  if (!check || check.method==='unavailable') return 'No verified stability check available.';
  const source=check.method==='independent_seeds'?'independent seeds':'batches from one run';
  const agreement=`${check.agreement}/${check.batches} ${source} chose the pooled roster and boost.`;
  const gain=check.min_gain==null?'':` Pooled move vs Keep ranged from ${signedPoints(check.min_gain)} to ${signedPoints(check.max_gain)}.`;
  const mismatch=check.matches_primary===false
    ? ` The pooled pick differs from the main optimiser. Pooled assets: ${check.pooled.assets.join(', ')}${check.pooled.boost?' · 2× '+check.pooled.boost:''}.`
    : '';
  return (check.review?'Review before making changes. ':'')+agreement+mismatch+gain;
}

function renderFantasyDecision(data) {
  checkStrategyEvidence(data);
  const weekend=data.weekend;
  renderFantasyReadiness(data);
  $('fantasyDecisionDeadline').textContent=weekend
    ? `${weekend.event} · ${weekend.open?'Team lock':'Team locked'} ${decisionTime(weekend.lock)}`
    : 'No upcoming team lock in the official schedule archive.';
  const stages=weekend?.sprint ? ['FP1','SQ','FIA'] : ['FP2','FP3'];
  const forecasts=stages.map(stage=>{
    const run=data.projections[stage];
    return run ? `${stage} forecast ${decisionTime(run.created_at)}` : `${stage} unavailable`;
  });
  const notes=stages.filter(stage=>data.notes[stage]).map(stage=>`${stage}: ${data.notes[stage]}`);
  const held=data.lineups.Keep;
  const keepDefault=data.selected_action?data.selected_action==='Keep':sprintKeepDefault(weekend,held || data.readiness?.team==='saved');
  const fia=data.projections.FIA?.sprint_grid;
  $('fantasySprintDefault').hidden=!keepDefault;
  const inferred=held?.boost && !data.plan?.held_boost ? `Keep boost defaults to ${held.boost}.` : '';
  $('fantasyDecisionStatus').textContent=[
    data.save_status==='saved'?'Decision saved locally.':'',
    data.save_status==='already_saved'?'This decision is already saved.':'', weekend?.open?forecasts.join(' · '):'',
    data.quote_time?`Prices captured ${decisionTime(data.quote_time)}.`:'',
    fia?`${fia.document.title}.`:'',
    fia?.pit_lane_starts?.length?`Pit-lane starts: ${fia.pit_lane_starts.join(', ')}.`:'',
    data.readiness?.prices==='stale'?'This quote is past the normal refresh interval.':'',
    data.selected_action?`Selected action: ${data.selected_action}.`:'',data.message,inferred,...notes,
    held && !data.lineups['Free transfers']?'No lineup fits the free transfers and selected assets.':'',
    held && data.lineups['Paid transfers allowed']?.transfer_penalty===0?'The highest projected lineup uses no paid transfers.':'',
  ].filter(Boolean).join(' ');
  const stability=$('fantasyStability');
  stability.hidden=!data.selected_action;
  stability.textContent=stabilityNote(data.stability);
  stability.classList.toggle('needs-review',Boolean(data.stability?.review));
  const comparison=data.keep_comparison ?? null;
  const rows=decisionRows(data.lineups,stages.filter(stage=>data.projections[stage]),data.primary_stage,comparison);
  $('fantasyDecisionTable').hidden=!rows.length;
  renderTable('fantasyDecisionTable',{columns:Object.keys(rows[0]||{}),rows},{sortable:false});
  const keepRow=rows.findIndex(row=>row.Lineup==='Keep');
  if(keepDefault && keepRow!==-1){
    $('fantasyDecisionTable').querySelector(`tr[data-row="${keepRow}"]`).classList.add('fantasy-default-lineup');
  }
  $('fantasyKeepNote').hidden=!held;
  $('fantasyKeepNote').textContent=comparison
    ? `Gain uses the ${data.primary_stage} forecast. Chance is the share of ${comparison.sample_size.toLocaleString('en-GB')} simulations that beat Keep after transfer costs.`
    : 'Win chances require a forecast with saved simulation draws.';
  renderTransferRisk(data);
}

function renderDecisionHistory(data) {
  $('fantasyDecisionHistory').hidden=!data.saved.length;
  const results=data.saved.flatMap(record=>Object.entries(record.lineups).map(([name,lineup])=>({
    Weekend:record.weekend.event,Team:record.team_name||record.team_slot||'—',Saved:decisionTime(record.saved_at),
    Forecast:record.primary_stage||'—',Selected:record.selected_action?(name===record.selected_action?'Yes':'No'):'—',...reviewRow(name,lineup,record.actual[name],record.lineups.Keep),
    ...(record.lineups.Keep && record.primary_stage?keepCells(name,lineup,record.primary_stage,record.keep_comparison):{}),
  })));
  const comparisonColumns=results.some(row=>'Expected gain vs Keep' in row)?['Expected gain vs Keep','Chance to beat Keep']:[];
  renderTable('fantasyDecisionResults',{columns:['Weekend','Team','Saved','Forecast','Selected',...reviewColumns,...comparisonColumns],rows:results},{sortable:false});
  renderFantasyReplay(data.archived_review);
}

function invalidateDecision(message) {
  clearTimeout(fantasyDecision.expiry);
  fantasyDecision.request++;
  fantasyDecision.token=null;
  fantasyDecision.plan=null;
  fantasyDecision.deadline=0;
  $('fantasyDecisionSave').disabled=true;
  $('fantasyDecisionDeadline').textContent='';
  $('fantasyDecisionStatus').textContent=message;
  $('fantasyReadiness').replaceChildren();
  $('fantasyDecisionTable').replaceChildren();
  $('fantasyRiskFilters').oninput=null;
  $('fantasyTransferRiskRows').replaceChildren();
  for(const id of ['fantasyDecisionTable','fantasyKeepNote','fantasyTransferRisk','fantasyStability','fantasySprintDefault']){
    $(id).hidden=true;
  }
}

function expireDecision() {
  const message='Market or deadline expired. Refresh before comparing.';
  invalidateDecision(message);
  if(strategyState.mode==='current')resetStrategy(message);
}

function watchDecision(request) {
  if(request!==fantasyDecision.request)return;
  const remaining=fantasyDecision.deadline-Date.now();
  if(!(remaining>0))return expireDecision();
  fantasyDecision.expiry=setTimeout(()=>watchDecision(request),Math.min(remaining,86400000));
}

function weekendKey(weekend) {
  return weekend ? [weekend.season,weekend.round,weekend.lock].join('/') : '';
}

async function refreshFantasyDecision(save=false) {
  if(startingTeam.loading || (save && fantasyDecision.saving))return;
  const plan=fantasyPlan();
  const encoded=JSON.stringify(plan);
  const token=save?fantasyDecision.token:null;
  if(save && (!token || encoded!==fantasyDecision.plan))return invalidateDecision('Team changed. Refresh before saving.');
  if(save && !(Date.now()<fantasyDecision.deadline))return expireDecision();
  invalidateDecision(save?'Saving decision…':'Checking pre-lock forecasts…');
  const request=fantasyDecision.request;
  if(save)fantasyDecision.saving=true;
  try {
    const data=await api().fantasy_decision(plan,token);
    if(request!==fantasyDecision.request)return;
    if(encoded!==JSON.stringify(fantasyPlan()))return invalidateDecision('Team changed. Refresh before comparing.');
    renderDecisionHistory(data);
    if(weekendKey(data.weekend)!==weekendKey(startingTeam.weekend)){
      startingTeam.loaded=false;
      $('fantasyStartingSave').disabled=true;
      if(strategyState.mode==='current')resetStrategy('Weekend changed. Reload Fantasy.');
      return invalidateDecision('Weekend changed. Reopen Fantasy to load the new starting team.');
    }
    if(Object.keys(data.lineups).length || data.save_token){
      const deadline=Math.min(Date.parse(data.weekend?.lock),Date.parse(data.quote_expires_at));
      if(!startingTeam.loaded || !data.weekend?.open || data.readiness?.prices!=='fresh' ||
         !(Date.parse(data.quote_time)<=Date.now()) || !(deadline>Date.now()))return expireDecision();
      fantasyDecision.deadline=deadline;
      watchDecision(request);
      if(request!==fantasyDecision.request)return;
    }
    renderFantasyDecision(data);
    fantasyDecision.token=data.save_token;
    fantasyDecision.plan=encoded;
    $('fantasyDecisionSave').disabled=!data.save_token;
  } catch(error) {
    if(request!==fantasyDecision.request)return;
    if(strategyState.mode==='current')resetStrategy('Could not verify the current market. Run the plan again.');
    invalidateDecision(String(error?.message||error).replace(/^Error:\s*/,''));
  } finally {
    if(save)fantasyDecision.saving=false;
  }
}

const myTeamKey='f1sim.fantasy.myTeam';
const startingTeam={slot:'T1', selected:false, drafts:{}, assets:new Map(), saved:{}, weekend:null, loaded:false, loading:false, saving:false, request:0, expiry:null};
const startingDate=new Intl.DateTimeFormat('en-GB',{weekday:'short',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit',timeZone:'Europe/London',timeZoneName:'short'});

function storeFantasyDrafts() {
  if(!startingTeam.weekend)return;
  try { localStorage.setItem(myTeamKey+'/'+weekendKey(startingTeam.weekend),JSON.stringify({slot:startingTeam.slot,drafts:startingTeam.drafts})); } catch { /* storage blocked */ }
}

function saveMyFantasyTeam() {
  startingTeam.drafts[startingTeam.slot]={team:$('fantasyCurrent').value, bank:$('fantasyBank').value,
    free:$('fantasyFree').value, heldBoost:$('fantasyHeldBoost').value};
  storeFantasyDrafts();
}

function renderStartingRoster(selectedBoost=$('fantasyHeldBoost').value) {
  const codes=fantasyPlan().current;
  const missing=codes.filter(code=>!startingTeam.assets.has(code));
  const assets=codes.map(code=>startingTeam.assets.get(code)).filter(Boolean);
  const drivers=assets.filter(a=>a.asset_type==='driver');
  const currentBoost=$('fantasyHeldBoost');
  const boostOptions=drivers.filter(a=>a.active);
  currentBoost.replaceChildren(new Option('Choose driver',''), ...boostOptions.map(a=>new Option(a.name || a.code,a.code)));
  currentBoost.value=boostOptions.some(a=>a.code===selectedBoost) ? selectedBoost : '';
  const group=(label, items)=>items.length ? `<div><h3>${label}</h3><ul>${items.map(a=>`<li${a.active?'':' data-inactive'}>${escapeHtml(a.name || a.code)}${!a.active?'<small>Inactive</small>':a.code===currentBoost.value?'<small>2×</small>':''}</li>`).join('')}</ul></div>` : '';
  $('fantasyStartingRoster').innerHTML=group('Drivers',drivers)+group('Constructors',assets.filter(a=>a.asset_type==='constructor'));
  renderLineupPicker();
  const inactive=assets.filter(a=>!a.active).map(a=>a.name || a.code);
  const warning=$('fantasyStartingWarning');
  warning.textContent=startingTeam.assets.size && missing.length ? `Missing from the official market: ${missing.join(', ')}.` :
    inactive.length ? `Inactive: ${inactive.join(', ')}. You can save this lineup. Transfer comparison needs a replacement rule.` : '';
  warning.hidden=!warning.textContent;
  $('fantasyStartingSave').disabled=startingTeam.saving || !startingTeam.loaded || !startingTeam.weekend?.open ||
    !(Date.now()<Date.parse(startingTeam.weekend.lock)) || new Set(codes).size!==7 || codes.length!==7 || missing.length>0 ||
    drivers.length!==5 || !currentBoost.value || numeric($('fantasyBank').value)===null || Number($('fantasyBank').value)<0 ||
    numeric($('fantasyFree').value)===null || !Number.isInteger(Number($('fantasyFree').value)) || Number($('fantasyFree').value)<0;
}

// Lineup tiles: click a driver or constructor to add it to the held team, again to remove it.
// The text field stays the source of truth so saving and comparison logic are unchanged.
function toggleLineup(codes, code, kind, kinds, limits={driver:5,constructor:2}) {
  const list=codes.filter(Boolean);
  if(list.includes(code))return {codes:list.filter(c=>c!==code), message:''};
  const count=list.filter(c=>kinds[c]===kind).length;
  if(count>=limits[kind])return {codes:list, message:`Remove a ${kind} first: a team holds ${limits[kind]}.`};
  return {codes:[...list,code], message:''};
}
function lineupAssets() {
  if(startingTeam.assets.size)return [...startingTeam.assets.values()];
  const pool=fantasyPicker.pool;
  if(!pool)return [];
  return [...pool.drivers.map(a=>({...a,asset_type:'driver',active:true})),...pool.constructors.map(a=>({...a,asset_type:'constructor',active:true}))];
}
function renderLineupPicker() {
  const box=$('fantasyLineupPicker');
  const assets=lineupAssets();
  if(!assets.length){box.innerHTML='<p class="footnote">Asset tiles appear once an official market quote is available. You can still type codes below.</p>';return;}
  const held=new Set(fantasyPlan().current), boost=$('fantasyHeldBoost').value;
  const count=kind=>assets.filter(a=>a.asset_type===kind && held.has(a.code)).length;
  const tile=a=>`<button type="button" class="lineup-tile${held.has(a.code)?' held':''}" data-code="${escapeHtml(a.code)}" data-kind="${a.asset_type}" aria-pressed="${held.has(a.code)}"${a.active?'':' data-inactive'} title="${escapeHtml(a.name || a.code)}${a.active?'':' · inactive'}"><b>${escapeHtml(a.code)}</b>${a.code===boost?'<small>2×</small>':''}</button>`;
  const group=(kind,label,limit)=>`<div class="lineup-group"><span>${label} <b>${count(kind)}/${limit}</b></span>${assets.filter(a=>a.asset_type===kind).map(tile).join('')}</div>`;
  box.innerHTML=group('driver','Drivers',5)+group('constructor','Constructors',2);
}
function pickLineupTile(event) {
  const tile=event.target.closest('[data-code]');if(!tile)return;
  const kinds=Object.fromEntries(lineupAssets().map(a=>[a.code,a.asset_type]));
  const {codes,message}=toggleLineup(fantasyPlan().current,tile.dataset.code,tile.dataset.kind,kinds);
  if(message){$('fantasyStartingStatus').textContent=message;return;}
  const field=$('fantasyCurrent');
  field.value=codes.join(', ');
  field.dispatchEvent(new Event('input'));
  field.dispatchEvent(new Event('change'));
  renderLineupPicker();
}

function loadStartingSlot() {
  const saved=startingTeam.saved[startingTeam.slot];
  const plan=saved?.plan;
  const unsaved=startingTeam.drafts[startingTeam.slot];
  const draft=unsaved || (plan && {team:plan.current.join(', '),bank:plan.bank,free:plan.free_transfers,heldBoost:plan.held_boost});
  $('fantasyTeamSlot').value=startingTeam.slot;
  $('fantasyCurrent').value=draft?.team ?? '';
  $('fantasyBank').value=draft?.bank ?? '0';
  $('fantasyFree').value=draft?.free ?? '2';
  $('fantasyMine').open=!draft?.team;
  renderStartingRoster(draft?.heldBoost);
  $('fantasyStartingStatus').textContent=unsaved ? 'Unsaved changes.' : saved ? `Saved ${startingDate.format(new Date(saved.saved_at))}.` : 'Available before forecasts are ready.';
}

function applyStartingTeam(data) {
  startingTeam.weekend=data.weekend;
  startingTeam.assets=new Map(data.assets.map(a=>[a.code,a]));
  startingTeam.saved=data.saved;
  const weekend=data.weekend;
  $('fantasyStartingDeadline').textContent=weekend ? `${weekend.event} · Round ${weekend.round} · ${weekend.open?'Team lock':'Team locked'} ${startingDate.format(new Date(weekend.lock))}` : 'Waiting for the next official Fantasy deadline.';
  for(const option of $('fantasyTeamSlot').options) {
    const name=data.saved[option.value]?.name || (option.value==='T3'?'Tool team':'');
    option.textContent=name ? `${option.value} · ${name}` : option.value;
  }
}

function watchStartingLock() {
  clearTimeout(startingTeam.expiry);
  if(!startingTeam.weekend?.open)return;
  const remaining=Date.parse(startingTeam.weekend.lock)-Date.now();
  if(remaining>0){
    startingTeam.expiry=setTimeout(watchStartingLock,Math.min(remaining,86400000));
    return;
  }
  $('fantasyStartingSave').disabled=true;
  $('fantasyStartingDeadline').textContent=startingTeam.weekend.event+' · Team locked';
}

async function openFantasyPicker() {
  const request=++startingTeam.request;
  startingTeam.loading=true;
  fantasyPicker.pool=null;
  clearFantasyScenario('Checking weekend…');
  invalidateDecision('Checking weekend…');
  const fields=['fantasyTeamSlot','fantasyCurrent','fantasyBank','fantasyFree','fantasyHeldBoost'];
  fields.forEach(id=>$(id).disabled=true);
  $('fantasyStartingSave').disabled=true;
  try {
    const data=await api().fantasy_starting_team();
    if(request!==startingTeam.request)return;
    const sameEvent=startingTeam.loaded && weekendKey(startingTeam.weekend)===weekendKey(data.weekend);
    applyStartingTeam(data);
    startingTeam.loaded=true;
    if(!sameEvent) {
      resetStrategy('Weekend changed. Run the plan again.');
      fantasyPicker.choices={};
      strategyState.used={};
      $('fantasyStrategyUsed').querySelectorAll('input').forEach(el=>el.checked=false);
      renderChipGuide();
      loadMyFantasyTeam();
      if(!startingTeam.selected && !startingTeam.drafts.T1?.team && data.saved.T2 && !data.saved.T1)startingTeam.slot='T2';
      loadStartingSlot();
    } else renderStartingRoster();
    watchStartingLock();
  } catch(error) {
    if(request!==startingTeam.request)return;
    startingTeam.loaded=false;
    $('fantasyStartingStatus').textContent=String(error?.message||error).replace(/^Error:\s*/,'');
    resetStrategy('Could not verify the starting team.');
    invalidateDecision('Could not load the starting team. Reopen Fantasy to retry.');
    return;
  } finally {
    if(request===startingTeam.request){
      startingTeam.loading=false;
      fields.forEach(id=>$(id).disabled=false);
    }
  }
  await Promise.all([pickFantasyTeam(),refreshFantasyDecision(),refreshFantasyTeams(),refreshFantasyBoard()]);
}

async function saveStartingTeam() {
  if($('fantasyStartingSave').disabled || !(Date.now()<Date.parse(startingTeam.weekend?.lock)))return;
  const request=startingTeam.request;
  invalidateDecision('Saving starting team…');
  const slot=startingTeam.slot;
  const plan={...fantasyPlan(),held_boost:$('fantasyHeldBoost').value};
  const draft=startingTeam.drafts[slot];
  startingTeam.saving=true;
  renderStartingRoster();
  try {
    const data=await api().fantasy_starting_team(slot,plan,startingTeam.weekend);
    if(request!==startingTeam.request || weekendKey(data.weekend)!==weekendKey(startingTeam.weekend))return;
    applyStartingTeam(data);
    if(startingTeam.drafts[slot]===draft) {
      delete startingTeam.drafts[slot];
      storeFantasyDrafts();
      if(startingTeam.slot===slot)$('fantasyStartingStatus').textContent=`Saved ${startingDate.format(new Date(data.saved[slot].saved_at))}.`;
    }
    await Promise.all([refreshFantasyDecision(),refreshFantasyTeams(),refreshFantasyBoard()]);
  } catch(error) {
    if(request!==startingTeam.request)return;
    invalidateDecision('Starting team could not be saved. Refresh before comparing.');
    if(startingTeam.slot===slot)$('fantasyStartingStatus').textContent=String(error?.message||error).replace(/^Error:\s*/,'');
  } finally {
    startingTeam.saving=false;
    renderStartingRoster();
  }
}

function loadMyFantasyTeam() {
  try {
    startingTeam.drafts={};
    startingTeam.selected=false;
    startingTeam.slot='T1';
    if(!startingTeam.weekend)return;
    const saved=JSON.parse(localStorage.getItem(myTeamKey+'/'+weekendKey(startingTeam.weekend))||'null');
    if(saved?.drafts){startingTeam.drafts=saved.drafts;startingTeam.slot=['T2','T3'].includes(saved.slot)?saved.slot:'T1';startingTeam.selected=true;}
  } catch { /* storage blocked */ }
}
const strategyChipNames={
  autopilot:'Autopilot', triple_boost:'Triple Boost', no_negative:'No Negative',
  wildcard:'Wildcard', limitless:'Limitless', final_fix:'Final Fix',
};
const strategyReasons={
  already_used:'Already used this season.',
  post_qualifying_only:'Evaluate after qualifying, before the race.',
  unlocks_after_first_round:'Available after the first round.',
  needs_aligned_simulated_scores:'Requires matched driver scores from the same simulated races.',
  needs_per_category_scoring:'Requires a simulation breakdown by scoring category.',
};
const strategyState={request:0, mode:null, expiry:null, source:null, pendingEvidence:null, used:{}};
const strategyMoney=value=>Number.isFinite(value)?`$${value.toFixed(1)}m`:'—';
const strategyBoost=team=>[team.boost && '2× '+team.boost,team.triple && '3× '+team.triple].filter(Boolean).join(' · ') || '—';
const strategyMoves=team=>team.transfers_in.length
  ? `Out ${team.transfers_out.join(', ')} → In ${team.transfers_in.join(', ')}` : 'No transfers';

function strategyTables(data) {
  const alternatives=data.alternatives.map(team=>({
    Strategy:team.name, Transfers:strategyMoves(team), Boost:strategyBoost(team),
    'Net points':Number.isFinite(team.points)?team.points.toFixed(1):'—',
  }));
  const prices=data.prices.map(asset=>{
    const row={Asset:asset.code};
    data.steps.forEach((step,i)=>{
      row[`R${step.round} · ${i?'estimate':'market'}`]=strategyMoney(asset.prices[i]);
    });
    if(data.steps.length>1) {
      const delta=asset.prices[data.steps.length-1]-asset.prices[0];
      row.Change=Number.isFinite(delta)?(delta>0?'+':delta<0?'−':'')+strategyMoney(Math.abs(delta)):'—';
    }
    return row;
  });
  return {alternatives,prices};
}

function strategyCards(data) {
  const e=escapeHtml;
  const steps=data.steps.map(step=>`<article>
    <small>R${e(step.round)} · ${e(step.event)}</small>
    <strong>${e(strategyMoves(step))}</strong>
    <p>${e(step.assets.join(' · '))}</p>
    <p>${e(strategyBoost(step))} · ${e(step.expected_points.toFixed(1))} net pts</p>
    <small>${e(strategyMoney(step.bank))} bank · ${e(step.next_free)} free next round · ${e(step.transfer_penalty)} penalty pts</small>
  </article>`).join('');
  const chips=data.chips.map(row=>{
    const pick=row.chip===data.recommended && row.available;
    const team=row.lineup;
    const status=row.available?'Available':'Unavailable';
    return `<article data-pick="${Boolean(pick)}">
      <small>${pick?'Suggested this round':status}</small>
      <strong>${e(strategyChipNames[row.chip] || row.chip)}</strong>
      ${row.gain!=null?`<p>${e(signedPoints(row.gain))} gain · ${e(optionalPoints(row.reserve))} reserve</p>`:''}
      ${row.reason?`<p>${e(strategyReasons[row.reason] || row.reason)}</p>`:''}
      ${team?`<p>${e([...team.drivers,...team.constructors].join(' · '))}</p><small>${row.chip==='autopilot'?'Automatic 2× driver':e(strategyBoost(team))}${team.restores?' · Original roster returns next round':''}</small>`:''}
    </article>`;
  }).join('');
  return {steps,chips};
}

// Season guide values from the 2023-26 replay study (docs/fantasy-season-strategy.md).
const chipGuide=[
  {chip:'limitless', gain:'+87 early · about +58 late', when:'Early in the season, on a high-scoring round'},
  {chip:'triple_boost', gain:'+47', when:'Any time a driver stands out'},
  {chip:'no_negative', gain:'+24 on a Sprint · +15 otherwise', when:'Sprint weekends'},
  {chip:'autopilot', gain:'+3', when:'Low value; play it when nothing else fits'},
  {chip:'wildcard', gain:'No gain as a one-week move', when:'Only inside a multi-week transfer plan'},
  {chip:'final_fix', gain:'Not modelled', when:'Decide after qualifying'},
];
const CASH_POINTS_PER_RACE=1.7;
function cashValue(racesLeft) {
  const races=Math.max(0,Math.round(Number(racesLeft)||0));
  return {races, points:Math.round(CASH_POINTS_PER_RACE*races*10)/10};
}

function renderChipGuide() {
  const used=new Set(Array.from($('fantasyStrategyUsed').querySelectorAll('input:checked'),el=>el.value));
  $('fantasyChipGuide').innerHTML=`<table class="chip-guide"><thead><tr><th>Chip</th><th>Typical gain per season</th><th>When it pays</th><th>Status</th></tr></thead><tbody>${
    chipGuide.map(row=>`<tr data-used="${used.has(row.chip)}"><td>${escapeHtml(strategyChipNames[row.chip])}</td><td>${escapeHtml(row.gain)}</td><td>${escapeHtml(row.when)}</td><td>${used.has(row.chip)?'Used':'Available'}</td></tr>`).join('')}</tbody></table>`;
}

function chipCalendarGrid(calendar) {
  const rounds=(Array.isArray(calendar)?calendar:[]).map(({round,event,sprint,chip,gain})=>({round,event,sprint,chip,gain}));
  const chips=chipGuide.map(row=>row.chip);
  const rows=chips.map(chip=>({chip, cells:rounds.map(r=>{
    if(r.chip!==chip)return null;
    if(chip==='final_fix')return {kind:'review'};
    return Number.isFinite(r.gain)?{kind:'play',gain:r.gain}:{kind:'reassess'};
  })})).filter(row=>row.cells.some(Boolean));
  return {rounds,rows};
}

function renderChipGrid(calendar) {
  const {rounds,rows}=chipCalendarGrid(calendar);
  const cash=cashValue(rounds.length);
  $('fantasyCashValue').textContent=rounds.length?`Bank value: $1m is worth about ${cash.points} pts over the ${cash.races} rounds left (about ${CASH_POINTS_PER_RACE} pts per round).`:'';
  if(!rows.length){$('fantasyChipGrid').innerHTML='';return;}
  const head=rounds.map(r=>`<th title="${escapeHtml(r.event)}">R${escapeHtml(r.round)}${r.sprint?'<small>S</small>':''}</th>`).join('');
  const body=rows.map(row=>`<tr><th>${escapeHtml(strategyChipNames[row.chip])}</th>${row.cells.map(cell=>!cell?'<td></td>':
    cell.kind==='play'?`<td data-kind="play">${escapeHtml(signedPoints(cell.gain).replace(' pts',''))}</td>`:
    cell.kind==='review'?'<td data-kind="review" title="Review after qualifying">after quali</td>':'<td data-kind="reassess" title="No points estimate yet">recheck</td>').join('')}</tr>`).join('');
  $('fantasyChipGrid').innerHTML=`<table class="chip-grid"><thead><tr><th>Chip</th>${head}</tr></thead><tbody>${body}</tbody></table>`;
}

function renderChipCalendar(calendar) {
  const rows=Array.isArray(calendar)?calendar:[];
  $('fantasyCalendarNote').textContent=rows.length
    ? 'Advisory only. This plan compares all remaining rounds using estimated gains. It can differ from the opening round suggestion above.'
    : 'No season calendar available for this plan.';
  $('fantasyChipCalendar').innerHTML=rows.map(({round,event,sprint,chip,gain})=>{
    const review=chip==='final_fix';
    const play=chip && !review && Number.isFinite(gain);
    const name=strategyChipNames[chip] || chip;
    const action=review?'Review Final Fix after qualifying':play?name:chip?'Reassess '+name:'Hold';
    const points=play?' · '+signedPoints(gain):'';
    return `<li data-play="${Boolean(play)}">R${escapeHtml(round)} · ${escapeHtml(event)}${sprint?' · Sprint':''}
      <strong>${escapeHtml(action+points)}</strong></li>`;
  }).join('');
}

async function checkFantasyOpener() {
  const button=$('fantasyOpenerRefresh');
  if(button.disabled)return;
  button.disabled=true;
  const status=$('fantasyOpenerStatus');
  const report=$('fantasyOpenerReport');
  report.hidden=true;
  status.textContent='Loading archived 2027 evidence…';
  try {
    const data=await api().fantasy_readiness();
    if(data?.season!==2027 || !Array.isArray(data.checks) || !data.checks.length ||
        !Number.isFinite(Date.parse(data.checked_at))) {
      status.textContent=data?.message || '2027 readiness evidence is unavailable.';
      return;
    }
    const passed=data.checks.filter(row=>row.passed===true).length;
    const stamp=new Date(data.checked_at).toLocaleString('en-GB',{dateStyle:'medium',timeStyle:'short',timeZone:'UTC'});
    status.textContent=[`Archived ${stamp} UTC`,`${passed} of ${data.checks.length} checks passed`,data.message].filter(Boolean).join(' · ');
    $('fantasyOpenerSummary').textContent=`${data.opener} · ${data.rounds} rounds · ${data.sprints} Sprints · ${data.drivers} drivers · ${data.teams} teams`;
    $('fantasyOpenerChecks').innerHTML=data.checks.map(({name,passed,detail})=>
      `<div><dt>${escapeHtml(name)}</dt><dd data-pass="${passed===true}">${escapeHtml(detail || (passed===true?'Passed':'Pending'))}</dd></div>`).join('');
    report.hidden=false;
  } catch {
    status.textContent='Unable to load the archived 2027 audit. Check the project workspace and retry.';
  } finally {
    button.disabled=false;
  }
}

function validStrategySections(data) {
  return Array.isArray(data?.sections) && data.sections.length && data.sections.every(section=>
    section?.title && Array.isArray(section.rows) && section.rows.length &&
    section.rows.every(row=>row?.name && row.value!=null && row.value!==''));
}

function renderStrategySections(report,data) {
  report.innerHTML=data.sections.map(({title,note,rows})=>
    `<article><h4>${escapeHtml(title)}</h4><dl>${rows.map(({name,value,detail})=>
      `<div><dt>${escapeHtml(name)}</dt><dd>${escapeHtml(value)}</dd>${detail?`<dd>${escapeHtml(detail)}</dd>`:''}</div>`
    ).join('')}</dl>${note?`<p class="footnote">${escapeHtml(note)}</p>`:''}</article>`
  ).join('');
}

async function refreshValidation2027() {
  const button=$('validation2027Refresh');
  if(button.disabled)return;
  const status=$('validation2027Status');
  const report=$('validation2027Report');
  button.disabled=true;
  report.hidden=true;
  report.innerHTML='';
  status.textContent='Checking local forecast results…';
  try {
    const data=await api().validation_2027();
    if(!Number.isFinite(Date.parse(data?.checked_at)) || !Array.isArray(data?.sections)) {
      status.textContent='Validation evidence is unavailable. Check the workspace and retry.';
      return;
    }
    const stamp=new Date(data.checked_at).toLocaleString('en-GB',{dateStyle:'medium',timeStyle:'short',timeZone:'UTC'});
    if(!data.sections.length) {
      status.textContent=`Checked ${stamp} UTC · ${data.message || 'No 2027 captures yet.'}`;
      return;
    }
    if(!validStrategySections(data)) {
      status.textContent='Validation report is incomplete. Check the workspace and retry.';
      return;
    }
    renderStrategySections(report,data);
    status.textContent=[`Checked ${stamp} UTC`,data.message].filter(Boolean).join(' · ');
    report.hidden=false;
  } catch {
    status.textContent='Could not read validation evidence. Try again.';
  } finally {
    button.disabled=false;
  }
}

async function toggleFantasyResearch() {
  const button=$('fantasyResearchToggle');
  const report=$('fantasyResearchReport');
  const status=$('fantasyResearchStatus');
  if(button.disabled)return;
  if(!report.hidden) {
    report.hidden=true;
    button.ariaExpanded='false';
    button.textContent='Compare results';
    return;
  }
  button.disabled=true;
  status.textContent='Loading historical comparisons…';
  try {
    const data=await api().fantasy_research();
    if(!validStrategySections(data)) {
      status.textContent=data?.message || 'Historical comparisons are unavailable.';
      return;
    }
    renderStrategySections(report,data);
    status.textContent=data.message || 'Historical results only. Live forecasts are unchanged.';
    report.hidden=false;
    button.ariaExpanded='true';
    button.textContent='Hide results';
  } catch {
    status.textContent='Could not load historical comparisons. Try again.';
  } finally {
    button.disabled=false;
  }
}

const strategyModelNames={
  baseline:'Baseline', direct:'Direct Fantasy (experimental)',
  hybrid:'50:50 hybrid (experimental)', form:'Historical form (experimental)'
};

function renderStrategy(data) {
  const source=$('fantasyStrategySource');
  source.parentElement.dataset.example=String(data.example);
  source.textContent=[data.example?'Historical example · synthetic team':'Current team '+$('fantasyTeamSlot').value,
    data.season,data.stage,strategyModelNames[data.model ?? 'baseline'],data.lock?'Lock '+decisionTime(data.lock):''].filter(Boolean).join(' · ');
  $('fantasyStrategyConfidence').textContent=[data.model_note,data.quote_time?'Prices captured '+decisionTime(data.quote_time):'',data.confidence].filter(Boolean).join(' · ');
  $('fantasyStrategyAdvice').textContent=data.recommended
    ? 'Chip option · '+strategyChipNames[data.recommended] : 'Chip options · no chip suggested';
  const {steps,chips}=strategyCards(data);
  $('fantasyStrategySteps').innerHTML=steps;
  $('fantasyStrategyChips').innerHTML=chips;
  renderChipCalendar(data.calendar);
  renderChipGrid(data.calendar);
  const {alternatives,prices}=strategyTables(data);
  renderTable('fantasyStrategyAlternatives',{columns:Object.keys(alternatives[0]||{}),rows:alternatives},{sortable:false});
  renderTable('fantasyStrategyPrices',{columns:Object.keys(prices[0]||{}),rows:prices});
  $('fantasyStrategyResult').hidden=false;
}

function resetStrategy(message='Inputs changed. Run the plan again.') {
  if(!strategyState.mode)return;
  strategyState.request++;
  strategyState.mode=null;
  strategyState.source=null;
  strategyState.pendingEvidence=null;
  clearTimeout(strategyState.expiry);
  $('fantasyStrategyResult').hidden=true;
  $('fantasyStrategyStatus').textContent=message;
}

function checkStrategyEvidence(data) {
  if(strategyState.mode!=='current')return;
  const source=strategyState.source;
  // A refreshed comparison may arrive while the rolling planner is still computing.
  if(!source){
    strategyState.pendingEvidence=data;
    return;
  }
  if(!data.weekend?.open || source.lock!==data.weekend.lock ||
      (data.readiness && data.readiness.prices!=='fresh') ||
      source.quote_time!==data.quote_time || source.job_id!==data.projections?.[data.primary_stage]?.job_id) {
    resetStrategy('Forecast, market or deadline changed. Run the plan again.');
  }
}

async function runStrategy(mode) {
  resetStrategy();
  const request=++strategyState.request;
  strategyState.mode=mode;
  const status=$('fantasyStrategyStatus');
  status.textContent=mode==='example'?'Loading historical example…':'Comparing transfer and chip options…';
  const plan=fantasyPlan();
  const used=Array.from($('fantasyStrategyUsed').querySelectorAll('input:checked'),el=>el.value);
  try {
    const model=$('fantasyStrategyModel').value || 'baseline';
    const data=await api().fantasy_strategy(plan,used,mode,model);
    if(request!==strategyState.request)return;
    if(JSON.stringify(plan)!==JSON.stringify(fantasyPlan()) ||
       model!==($('fantasyStrategyModel').value || 'baseline'))return resetStrategy();
    if(!data.ready)return resetStrategy(data.message || 'Strategy unavailable for this team.');
    if((data.model ?? 'baseline')!==model)return resetStrategy('The selected points model is unavailable.');
    if(Boolean(data.example)!==(mode==='example'))return resetStrategy('Unexpected strategy source.');
    if(!data.example) {
      const expire=()=>{
        const deadline=Math.min(Date.parse(data.lock),data.quote_expires_at?Date.parse(data.quote_expires_at):Infinity);
        const remaining=deadline-Date.now();
        if(!(remaining>0))return resetStrategy('Market or deadline expired. Refresh before planning.');
        strategyState.expiry=setTimeout(expire,Math.min(remaining,86400000));
      };
      expire();
      if(request!==strategyState.request)return;
      strategyState.source={lock:data.lock,job_id:data.job_id,quote_time:data.quote_time};
      if(strategyState.pendingEvidence){
        checkStrategyEvidence(strategyState.pendingEvidence);
        strategyState.pendingEvidence=null;
        if(request!==strategyState.request)return;
      }
    }
    renderStrategy(data);
    status.textContent=data.message || 'Review the opening round before making changes.';
  } catch(error) {
    if(request===strategyState.request)resetStrategy(String(error?.message||error).replace(/^Error:\s*/,''));
  }
}

function initStrategy() {
  const model=$('fantasyStrategyModel');
  const updateModel=()=>{
    const exampleOnly=(model.value || 'baseline')!=='baseline';
    $('fantasyStrategyRun').disabled=exampleOnly;
    $('fantasyDirectHint').hidden=!exampleOnly;
    resetStrategy();
  };
  updateModel();
  model.addEventListener('change',updateModel);
  $('fantasyOpenerRefresh').addEventListener('click',checkFantasyOpener);
  $('validation2027Refresh').addEventListener('click',refreshValidation2027);
  $('fantasyResearchToggle').addEventListener('click',toggleFantasyResearch);
  const field=$('fantasyStrategyUsed');
  field.insertAdjacentHTML('beforeend',Object.entries(strategyChipNames).map(([key,label])=>
    `<label><input type="checkbox" value="${key}"> ${label}</label>`).join(''));
  renderChipGuide();
  field.addEventListener('change',()=>{
    strategyState.used[$('fantasyTeamSlot').value]=Array.from(field.querySelectorAll('input:checked'),el=>el.value);
    renderChipGuide();
    resetStrategy();
  });
  $('fantasyTeamSlot').addEventListener('change',()=>{
    const used=strategyState.used[$('fantasyTeamSlot').value] || [];
    field.querySelectorAll('input').forEach(el=>{el.checked=used.includes(el.value);});
    renderChipGuide();
    resetStrategy();
  });
  ['fantasyCurrent','fantasyBank','fantasyFree','fantasyHeldBoost','fantasyBudget','fantasyBoost'].forEach(id=>
    $(id).addEventListener('input',()=>{
      resetStrategy();
      invalidateDecision('Inputs changed. Refresh before comparing.');
      clearFantasyScenario('Inputs changed. Pick a team to recalculate.');
    }));
  $('fantasyStrategyRun').addEventListener('click',()=>runStrategy('current'));
  $('fantasyStrategyExample').addEventListener('click',()=>runStrategy('example'));
}

// The Fantasy view is split into panes so the weekly decision is not buried under planning and data.
const fantasyPanes=['week','chips','review','data'];
const fantasyPaneKey='raceworkbench.fantasyPane';
// Side-by-side team columns: each saved team's suggested move against Keep.
const fantasyTeams={request:0};
function teamColumnView(team) {
  const name=team.name || (team.slot==='T3'?'Tool team':'');
  const view={slot:team.slot, title:name?`${team.slot} · ${name}`:team.slot, saved:Boolean(team.saved_at), rows:[]};
  if(!team.saved_at){
    view.headline='No team saved for this weekend';
    view.note=team.slot==='T3'?'Save its first team once. After that it starts each weekend from its own frozen pick.':'Edit to build it from tiles.';
    return view;
  }
  view.held=team.held;
  view.boost=team.held_boost;
  view.bank=team.bank;
  view.free=team.free_transfers;
  const options=team.options||[];
  if(!options.length){view.headline='Waiting for the comparison';view.note=team.message||'Forecasts or prices are not ready yet.';return view;}
  const suggested=options.find(o=>o.name===team.suggested)||options[0];
  view.headline=suggested.name==='Keep'?'Keep':transferMoves(suggested.name,suggested,true);
  view.suggestedName=suggested.name;
  view.gain=suggested.name==='Keep'?null:suggested.gain;
  view.chance=suggested.name==='Keep'?null:suggested.win;
  view.range=suggested.p10==null?null:[suggested.p10,suggested.p90];
  view.stage=team.primary_stage;
  if(team.sprint_keep)view.note='Sprint weekend: hold the team, as the live policy does.';
  view.rows=options.map(o=>({name:o.name, move:transferMoves(o.name,o,true), boost:o.boost||'—',
    projected:o.projected, gain:o.name==='Keep'?null:o.gain, chance:o.name==='Keep'?null:o.win,
    suggested:o.name===suggested.name}));
  return view;
}

function renderTeamColumns(data) {
  const columns=(data?.teams||[]).map(teamColumnView);
  const html=columns.map(view=>{
    const facts=view.saved?`<p class="team-col-held">${escapeHtml((view.held||[]).join(' · '))}${view.boost?` <small>2× ${escapeHtml(view.boost)}</small>`:''}</p>
      <p class="team-col-meta">Bank $${Number(view.bank||0).toFixed(1)}m · ${escapeHtml(String(view.free ?? '—'))} free transfers${view.stage?` · ${escapeHtml(view.stage)} forecast`:''}</p>`:'';
    const numbers=view.gain==null&&view.chance==null?'':`<p class="team-col-numbers"><b>${escapeHtml(optionalPoints(view.gain))}</b>${view.chance==null?'':`<span>${escapeHtml(outcomePercent(view.chance))} to beat Keep</span>`}${view.range?`<span>P10 ${escapeHtml(signedPoints(view.range[0]))} · P90 ${escapeHtml(signedPoints(view.range[1]))}</span>`:''}</p>`;
    const table=view.rows.length?`<table class="team-col-table"><thead><tr><th>Option</th><th>Move</th><th>2×</th><th>xPts</th><th>vs Keep</th><th>Beat Keep</th></tr></thead><tbody>${view.rows.map(row=>`<tr${row.suggested?' class="suggested"':''}><td>${escapeHtml(row.name)}</td><td>${escapeHtml(row.move)}</td><td>${escapeHtml(row.boost)}</td><td>${row.projected==null?'—':Number(row.projected).toFixed(1)}</td><td>${escapeHtml(row.gain==null?'—':signedPoints(row.gain))}</td><td>${escapeHtml(row.chance==null?'—':outcomePercent(row.chance))}</td></tr>`).join('')}</tbody></table>`:'';
    return `<article class="team-col${view.saved?'':' empty'}" data-slot="${escapeHtml(view.slot)}"><header><h3>${escapeHtml(view.title)}</h3><button type="button" data-edit-slot="${escapeHtml(view.slot)}">Edit</button></header>
      ${facts}<p class="team-col-move"><span>Suggested</span><strong>${escapeHtml(view.headline)}</strong></p>${numbers}${view.note?`<p class="footnote">${escapeHtml(view.note)}</p>`:''}${table}</article>`;
  });
  $('fantasyTeamColumns').innerHTML=html.join('');
}

async function refreshFantasyTeams() {
  const request=++fantasyTeams.request;
  $('fantasyTeamsStatus').textContent='Comparing every saved team…';
  try {
    const data=await api().fantasy_teams();
    if(request!==fantasyTeams.request)return;
    renderTeamColumns(data);
    const ready=data.teams.filter(team=>team.options?.length).length;
    $('fantasyTeamsStatus').textContent=data.weekend?`${data.weekend.event} · ${ready} of ${data.teams.length} teams compared`:'Waiting for the next official Fantasy deadline.';
  } catch(error) {
    if(request!==fantasyTeams.request)return;
    $('fantasyTeamsStatus').textContent=String(error?.message||error).replace(/^Error:\s*/,'');
  }
}

// Market board: every priced asset with expected points, range and estimated next price.
const fantasyBoard={request:0};
function boardRows(data) {
  // Column names avoid the shared table formatter's percent rule for P10 and P90.
  const money=v=>v==null?null:Number(v).toFixed(1);
  const change=v=>v==null?null:`${v>0?'+':v<0?'−':''}$${Math.abs(v).toFixed(1)}m`;
  return (data?.rows||[]).map(row=>({
    Asset:row.code, Type:row.asset_type==='driver'?'Driver':'Constructor', Price:money(row.price),
    'Expected points':row.points==null?null:Number(row.points).toFixed(1),
    'Pts per $m':row.value==null?null:Number(row.value).toFixed(2),
    'Low points (P10)':row.range?Number(row.range[0]).toFixed(1):null,
    'High points (P90)':row.range?Number(row.range[1]).toFixed(1):null,
    'Next price':money(row.next_price),
    'Change':row.next_price==null?null:change(row.price_change ?? 0),
    'Held by':(row.held_by||[]).join(' '),
  }));
}

async function refreshFantasyBoard() {
  const request=++fantasyBoard.request;
  try {
    const data=await api().fantasy_market_board();
    if(request!==fantasyBoard.request)return;
    const rows=boardRows(data);
    $('fantasyBoardStatus').textContent=!data.weekend ? 'Waiting for the next official Fantasy deadline.' : data.message || (data.stage
      ? `${data.stage} forecast · ${rows.length} assets · next price is the walk-forward estimate${data.price_model?'':' (not enough completed rounds yet, so prices are held)'}`
      : 'Prices only. Expected points appear once a forecast is ready.');
    renderTable('fantasyBoardTable',{columns:Object.keys(rows[0]||{}),rows});
  } catch(error) {
    if(request!==fantasyBoard.request)return;
    $('fantasyBoardStatus').textContent=String(error?.message||error).replace(/^Error:\s*/,'');
  }
}

function editTeamSlot(event) {
  const slot=event.target.closest('[data-edit-slot]')?.dataset.editSlot;
  if(!slot)return;
  const select=$('fantasyTeamSlot');
  select.value=slot;
  select.dispatchEvent(new Event('change'));
  $('fantasyMine').open=true;
  $('fantasyMine').scrollIntoView?.({behavior:'smooth',block:'center'});
}

function fantasyPaneFor(name) { return fantasyPanes.includes(name) ? name : 'week'; }
function showFantasyPane(name) {
  const pane=fantasyPaneFor(name);
  $('view-fantasy').querySelectorAll('.fantasy-pane').forEach(el=>{el.hidden=el.dataset.pane!==pane;});
  $('fantasyTabs').querySelectorAll('.fantasy-tab').forEach(el=>el.setAttribute('aria-pressed',String(el.dataset.pane===pane)));
  try { localStorage.setItem(fantasyPaneKey,pane); } catch { /* storage blocked */ }
}
function initFantasyPanes() {
  let saved=null;
  try { saved=localStorage.getItem(fantasyPaneKey); } catch { /* storage blocked */ }
  showFantasyPane(saved);
  $('fantasyTabs').addEventListener('click',event=>{
    const pane=event.target.closest('[data-pane]')?.dataset.pane;
    if(pane)showFantasyPane(pane);
  });
}

function initFantasyPicker() {
  initFantasyPanes();
  $('fantasyLineupPicker').addEventListener('click',pickLineupTile);
  $('fantasyTeamColumns').addEventListener('click',editTeamSlot);
  initStrategy();
  const refresh=()=>{safeAction(pickFantasyTeam);safeAction(()=>refreshFantasyDecision());};
  $('fantasyTeamSlot').addEventListener('change',()=>{
    startingTeam.slot=$('fantasyTeamSlot').value;
    startingTeam.selected=true;
    storeFantasyDrafts();
    loadStartingSlot();
    refresh();
  });
  ['fantasyCurrent','fantasyBank','fantasyFree','fantasyHeldBoost'].forEach(id=>$(id).addEventListener('input',()=>{
    renderStartingRoster();saveMyFantasyTeam();
    $('fantasyStartingStatus').textContent='Unsaved changes.';
  }));
  ['fantasyCurrent','fantasyBank','fantasyFree','fantasyHeldBoost','fantasyBudget','fantasyBoost'].forEach(id=>$(id).addEventListener('change',refresh));
  $('fantasyStartingSave').addEventListener('click',()=>safeAction(saveStartingTeam));
  $('fantasyDecisionRefresh').addEventListener('click',()=>safeAction(()=>refreshFantasyDecision()));
  $('fantasyDecisionSave').addEventListener('click',()=>safeAction(()=>refreshFantasyDecision(true)));
  $('fantasySeasonEvidence').addEventListener('toggle',event=>{
    if(event.currentTarget.open)safeAction(loadFantasySeasonEvidence);
  });
  $('fantasyEvidenceRound').addEventListener('change',renderFantasyEvidenceRound);
  setInterval(()=>{
    if(!fantasyDecision.saving && !document.hidden && $('view-fantasy').classList.contains('active')){
      safeAction(()=>refreshFantasyDecision());
      safeAction(refreshFantasyTeams);
    }
  },60000);
  $('fantasyPick').addEventListener('click',()=>safeAction(pickFantasyTeam));
  $('fantasyPool').addEventListener('click',event=>{
    const code=event.target.closest('[data-asset]')?.dataset.asset;if(!code)return;
    const next={auto:'locked',locked:'out',out:'auto'}[fantasyPicker.choices[code]||'auto'];
    if(next==='auto')delete fantasyPicker.choices[code];else fantasyPicker.choices[code]=next;
    resetStrategy();
    safeAction(pickFantasyTeam);safeAction(()=>refreshFantasyDecision());
  });
}

if (typeof module !== 'undefined' && module.exports) module.exports = { boardRows, cashValue, chipCalendarGrid, teamColumnView, fantasyPaneFor, toggleLineup, transferCriteria, stabilityNote, decisionRows, fantasyAnswers, riskRewardPoints, signedPoints, sprintKeepDefault, transferRiskRows };
