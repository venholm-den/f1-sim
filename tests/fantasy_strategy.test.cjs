const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const script = fs.readFileSync(path.join(__dirname, '../portable_app/web/fantasy.js'), 'utf8');
const html = fs.readFileSync(path.join(__dirname, '../portable_app/web/index.html'), 'utf8');

function fixture(request) {
  const nodes = {};
  const $ = id => {
    assert.ok(html.includes('id="' + id + '"'), 'missing target ' + id);
    return nodes[id] ??= {value:'', checked:false, hidden:true, parentElement:{dataset:{}},
      querySelectorAll:()=>[{value:'wildcard'}]};
  };
  const sandbox = vm.createContext({
    $, api:()=>({fantasy_strategy:request}), numeric:Number, setTimeout:()=>1, clearTimeout:()=>{},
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
