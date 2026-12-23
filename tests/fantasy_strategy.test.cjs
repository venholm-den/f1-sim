const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const script = fs.readFileSync(path.join(__dirname, '../portable_app/web/fantasy.js'), 'utf8');
const html = fs.readFileSync(path.join(__dirname, '../portable_app/web/index.html'), 'utf8');

function fixture(request,readiness,research,validation) {
  const nodes = {};
  const $ = id => {
    assert.ok(html.includes('id="' + id + '"'), 'missing target ' + id);
    return nodes[id] ??= {value:'', checked:false, hidden:true, parentElement:{dataset:{}},
      insertAdjacentHTML:()=>{},addEventListener(event,handler){this[event]=handler;},
      querySelectorAll:()=>[{value:'wildcard'}]};
  };
  const sandbox = vm.createContext({
    $, api:()=>({fantasy_strategy:request,fantasy_readiness:readiness,fantasy_research:research,validation_2027:validation}), numeric:Number, setTimeout:()=>1, clearTimeout:()=>{},
    escapeHtml:v=>String(v).replaceAll('<','&lt;'), renderTable:(id,t)=>{$(id).rows=t.rows;},
  });
  vm.runInContext(script,sandbox);
  return { $, ...sandbox };
}

function example() {
  const step={round:5,event:'<example>',assets:['A','B'],boost:'A',transfers_in:['A'],transfers_out:['C'],
    expected_points:50,bank:.2,next_free:2,transfer_penalty:0};
  return {ready:true,example:true,stage:'FP2',season:2026,confidence:'Low',recommended:'triple_boost',
    steps:[step,{...step,round:6}],chips:[{chip:'triple_boost',gain:18,reserve:10,available:true,
      lineup:{drivers:['A','B'],constructors:['X'],boost:'A',triple:'B'}},
      {chip:'final_fix',available:false,reason:'<locked>'}],
    alternatives:[{...step,name:'Keep',points:0,transfers_in:[]}], prices:[{code:'A',prices:[10,9.5]}]};
}

test('historical plan has provenance, escaped labels and distinct chip alternatives', async ()=>{
  const ui=fixture(async (plan,used,mode)=>{
    assert.equal(mode,'example');
    assert.equal(used.join(','),'wildcard');
    return example();
  });
  await ui.runStrategy('example');
  assert.equal(ui.$('fantasyStrategyResult').hidden,false);
  assert.match(ui.$('fantasyStrategySource').textContent,/Historical example.*synthetic.*2026/);
  assert.match(ui.$('fantasyStrategySteps').innerHTML,/&lt;example>/);
  assert.match(ui.$('fantasyStrategySteps').innerHTML,/Out C → In A/);
  assert.match(ui.$('fantasyStrategyChips').innerHTML,/2× A · 3× B/);
  assert.match(ui.$('fantasyStrategyChips').innerHTML,/&lt;locked>/);
  assert.equal(ui.$('fantasyStrategyPrices').rows[0].Change,'−$0.5m');
  assert.equal(ui.$('fantasyStrategyAlternatives').rows[0]['Net points'],'0.0');
});

test('late historical response cannot replace a new unavailable request', async ()=>{
  let finish;
  const ui=fixture((plan,used,mode)=>mode==='example'?new Promise(resolve=>{finish=resolve;}):
    {ready:false,message:'Missing quote'});
  const slow=ui.runStrategy('example');
  await ui.runStrategy('current');
  finish(example());
  await slow;
  assert.equal(ui.$('fantasyStrategyResult').hidden,true);
  assert.equal(ui.$('fantasyStrategyStatus').textContent,'Missing quote');
});

test('current plans fail closed on expiry and changing forecast inputs', async ()=>{
  const data={...example(),example:false,lock:'2020-01-01T00:00:00Z',job_id:'job',quote_time:'2026-01-01T00:00:00Z'};
  const ui=fixture(()=>data);
  await ui.runStrategy('current');
  assert.equal(ui.$('fantasyStrategyResult').hidden,true);
  data.lock='2099-01-01T00:00:00Z';
  await ui.runStrategy('current');
  const evidence={weekend:{open:true,lock:data.lock},primary_stage:'FP2',projections:{FP2:{job_id:'job'}},quote_time:data.quote_time};
  ui.checkStrategyEvidence(evidence);
  assert.equal(ui.$('fantasyStrategyResult').hidden,false);
  ui.checkStrategyEvidence({...evidence,quote_time:'updated'});
  assert.equal(ui.$('fantasyStrategyResult').hidden,true);
});

test('chip cards distinguish automatic boosts, temporary teams and unavailable evidence', ()=>{
  const ui=fixture(()=>example());
  const data=example();
  const lineup={drivers:['A','B'],constructors:['X'],boost:'A'};
  data.chips=[{chip:'autopilot',available:true,lineup},
    {chip:'limitless',available:true,lineup:{...lineup,restores:true}},
    {chip:'no_negative',available:false,reason:'needs_per_category_scoring'}];
  const cards=ui.strategyCards(data).chips;
  assert.match(cards,/Automatic 2× driver/);
  assert.match(cards,/Original roster returns next round/);
  assert.match(cards,/breakdown by scoring category/);
});

test('expired quote invalidates an otherwise open plan',async ()=>{
  const ui=fixture(()=>({...example(),example:false,lock:'2099-01-01T00:00:00Z',
    quote_expires_at:'2020-01-01T00:00:00Z'}));
  await ui.runStrategy('current');
  assert.equal(ui.$('fantasyStrategyResult').hidden,true);
  assert.match(ui.$('fantasyStrategyStatus').textContent,/expired/);
});

test('direct model is opt-in, identified in the result and invalidated on change', async ()=>{
  const ui=fixture(async (plan,used,mode,model)=>{
    assert.equal(mode,'example');
    assert.equal(model,'direct');
    return {...example(),model,model_note:'Paired scores'};
  });
  ui.initStrategy();
  const select=ui.$('fantasyStrategyModel');
  select.value='direct';
  select.change();
  assert.equal(ui.$('fantasyStrategyRun').disabled,true);
  assert.equal(ui.$('fantasyDirectHint').hidden,false);
  await ui.runStrategy('example');
  assert.match(ui.$('fantasyStrategySource').textContent,/Direct Fantasy .*experimental/);
  assert.match(ui.$('fantasyStrategyConfidence').textContent,/Paired scores/);
  select.value='baseline';
  select.change();
  assert.equal(ui.$('fantasyStrategyRun').disabled,false);
  assert.equal(ui.$('fantasyStrategyResult').hidden,true);
});

test('a missing direct forecast never substitutes a baseline plan', async ()=>{
  const ui=fixture((plan,used,mode)=>mode==='current'?{ready:false,message:'No paired forecast'}:example());
  ui.$('fantasyStrategyModel').value='direct';
  await ui.runStrategy('current');
  assert.equal(ui.$('fantasyStrategyStatus').textContent,'No paired forecast');
  await ui.runStrategy('example');
  assert.match(ui.$('fantasyStrategyStatus').textContent,/points model is unavailable/);
  assert.equal(ui.$('fantasyStrategyResult').hidden,true);
});

test('calendar includes every round and treats Final Fix as a conditional review', async ()=>{
  const calendar=Array.from({length:20},(_,i)=>({round:i+5,event:'<venue>',sprint:i===0,
    chip:i===0?'triple_boost':i===19?'final_fix':null,gain:i===0?12:9}));
  const ui=fixture(()=>({...example(),calendar}));
  await ui.runStrategy('example');
  const rows=ui.$('fantasyChipCalendar').innerHTML;
  assert.equal(rows.match(/<li /g).length,20);
  assert.match(rows,/R5 · &lt;venue> · Sprint/);
  assert.match(rows,/Triple Boost · \+12.0 pts/);
  assert.match(rows,/Hold/);
  assert.match(rows,/R24 .*\n.*Review Final Fix after qualifying/);
  assert.doesNotMatch(rows,/9.0 pts/);
  ui.renderChipCalendar([{round:7,event:'Test',chip:'autopilot',gain:null}]);
  assert.match(ui.$('fantasyChipCalendar').innerHTML,/Reassess Autopilot/);
  ui.renderChipCalendar(null);
  assert.equal(ui.$('fantasyChipCalendar').innerHTML,'');
});

test('readiness works without a plan or live event and hides stale results on failure',async ()=>{
  let attempts=0;
  const ui=fixture(undefined,async ()=>{
    if(attempts++)throw new Error('offline');
    return {season:2027,checked_at:'2026-12-17T12:00:00Z',rounds:24,sprints:10,teams:11,drivers:22,
      opener:'Bahrain',checks:[{name:'Reference',passed:true},{name:'Prices',passed:false,detail:'<missing>'}]};
  });
  ui.initStrategy();
  await ui.$('fantasyOpenerRefresh').click();
  assert.match(ui.$('fantasyOpenerSummary').textContent,/Bahrain · 24 rounds/);
  assert.match(ui.$('fantasyOpenerStatus').textContent,/Archived .*2026.*UTC.*1 of 2/);
  assert.match(ui.$('fantasyOpenerChecks').innerHTML,/data-pass="false">&lt;missing>/);
  assert.equal(ui.$('fantasyOpenerReport').hidden,false);
  await ui.checkFantasyOpener();
  assert.equal(ui.$('fantasyOpenerReport').hidden,true);
  assert.equal(ui.$('fantasyOpenerRefresh').disabled,false);
});

test('hybrid and form are identified and limited to examples',async ()=>{
  const ui=fixture((plan,used,mode,model)=>({...example(),model}));
  ui.initStrategy();
  const select=ui.$('fantasyStrategyModel');
  for(const [model,label] of [['hybrid','50:50 hybrid'],['form','Historical form']]){
    assert.ok(html.includes('<option value="'+model+'">'));
    select.value=model;
    select.change();
    assert.equal(ui.$('fantasyStrategyRun').disabled,true);
    assert.equal(ui.$('fantasyStrategyResult').hidden,true);
    await ui.$('fantasyStrategyExample').click();
    assert.ok(ui.$('fantasyStrategySource').textContent.includes(label));
    assert.equal(ui.$('fantasyStrategyResult').hidden,false);
  }
});

test('comparisons open on demand without a plan, escape evidence and recover from errors',async ()=>{
  let attempts=0;
  const ui=fixture(undefined,undefined,async ()=>{
    attempts++;
    if(attempts===2)throw new Error('offline');
    if(attempts===3)return {sections:[{title:'Broken',rows:[]}]};
    return {message:'Offline only',sections:[{title:'<title>',note:'<uncertain>',
      rows:[{name:'<name>',value:'<metric>',detail:'<source>'},{name:'Tied',value:0}]}]};
  });
  ui.initStrategy();
  const toggle=ui.$('fantasyResearchToggle');
  const report=ui.$('fantasyResearchReport');
  const status=ui.$('fantasyResearchStatus');
  assert.equal(attempts,0);
  await Promise.all([toggle.click(),toggle.click()]);
  assert.equal(attempts,1);
  assert.equal(toggle.ariaExpanded,'true');
  assert.equal(report.hidden,false);
  for(const text of ['title','name','metric','source','uncertain']){
    assert.ok(report.innerHTML.includes('&lt;'+text+'>'));
  }
  assert.match(report.innerHTML,/<dd>0<\/dd>/);
  await toggle.click();
  assert.equal(toggle.ariaExpanded,'false');
  assert.equal(report.hidden,true);
  await toggle.click();
  assert.match(status.textContent,/Try again/);
  assert.equal(report.hidden,true);
  await toggle.click();
  assert.match(status.textContent,/unavailable/);
  assert.equal(toggle.disabled,false);
  await toggle.click();
  assert.equal(report.hidden,false);
  assert.equal(status.textContent,'Offline only');
});

test('validation checks only on request, renders local evidence safely and drops stale results',async ()=>{
  const checked_at='2027-03-20T14:00:00Z';
  let loads=0;
  const ui=fixture(undefined,undefined,undefined,async ()=>{
    loads++;
    if(loads===2)return {checked_at,sections:[]};
    if(loads===3)throw new Error('missing workspace');
    if(loads===4)return {checked_at:'bad',sections:[]};
    if(loads===5)return {checked_at,sections:[{title:'Invalid',rows:[]}]};
    return {checked_at,message:'Review only',sections:['PRE','FP2','Q','Fantasy','Readiness'].map(stage=>({
      title:'<'+stage+'>',note:'<pending>',rows:[{name:'<scored>',value:0,detail:'<waiting>'}]}))};
  });
  ui.initStrategy();
  const button=ui.$('validation2027Refresh'),report=ui.$('validation2027Report'),status=ui.$('validation2027Status');
  assert.equal(loads,0);
  await Promise.all([button.click(),button.click()]);
  assert.equal(loads,1);
  assert.equal(report.hidden,false);
  assert.match(status.textContent,/Checked .*2027.*UTC.*Review only/);
  for(const text of ['PRE','FP2','Q','Fantasy','Readiness','scored','pending','waiting']){
    assert.ok(report.innerHTML.includes('&lt;'+text+'>'));
  }
  for(const pattern of [/No 2027 captures/,/Try again/,/unavailable/,/incomplete/]){
    await button.click();
    assert.match(status.textContent,pattern);
    assert.equal(report.hidden,true);
    assert.equal(report.innerHTML,'');
    assert.equal(button.disabled,false);
  }
  await button.click();
  assert.equal(report.hidden,false);
});

test('a comparison arriving during planning revokes a late plan from older evidence',async()=>{
  const lock='2099-01-01T00:00:00Z';
  let finish;
  const ui=fixture(()=>new Promise(resolve=>{finish=resolve;}));
  for (const job_id of ['old','new']){
    const planning=ui.runStrategy('current');
    ui.checkStrategyEvidence({weekend:{open:true,lock},primary_stage:'FP2',
      projections:{FP2:{job_id:'new'}},quote_time:'2026-01-01T00:00:00Z',readiness:{prices:'fresh'}});
    finish({...example(),example:false,lock,job_id,quote_time:'2026-01-01T00:00:00Z'});
    await planning;
    assert.equal(ui.$('fantasyStrategyResult').hidden,job_id==='old');
  }
});
