const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source=fs.readFileSync(path.join(__dirname,'../portable_app/web/fantasy.js'),'utf8');
const html=fs.readFileSync(path.join(__dirname,'../portable_app/web/index.html'),'utf8');
const now=Date.parse('2026-07-01T10:00:00Z');
const at=offset=>new Date(now+offset).toISOString();
const weekend={season:2026,round:7,event:'Test',open:true,lock:at(20000)};
const decision={weekend,quote_time:at(-1000),quote_expires_at:at(5000),save_token:'first',
  readiness:{prices:'fresh'},projections:{},notes:{},saved:[],lineups:{Keep:{}}};

function fixture() {
  const nodes={}, timers=new Map(), storage=new Map(), pending=[];
  let clock=now;
  function node(){
    const events={};
    return {value:'',style:{},options:[],classList:{toggle(){}},replaceChildren(){this.rows=[];},
      insertAdjacentHTML(){},querySelectorAll:()=>[],append(){},
      addEventListener(event,handler){(events[event]??=[]).push(handler);},
      fire(event){events[event].forEach(handler=>handler());}};
  }
  function $(id){
    assert.ok(html.includes('id="'+id+'"'),id);
    return nodes[id]??=node();
  }
  const backend={fantasy_decision:async()=>decision, fantasy_starting_team:async()=>({weekend,assets:[],saved:{}})};
  const ui=vm.createContext({
    $, api:()=>backend, numeric:Number, document:{createElement:node}, Option:class {},
    Date:class extends Date {static now(){return clock;}},
    setTimeout(fn,ms){timers.set(fn,ms);return fn;},clearTimeout:fn=>timers.delete(fn),setInterval(){},
    localStorage:{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)},
    safeAction:fn=>pending.push(fn()),escapeHtml:String,renderTable:(id,data)=>{$(id).rows=data.rows;},
  });
  vm.runInContext(source+'\npickFantasyTeam=async()=>{};',ui);
  ui.initFantasyPicker();
  return { $, backend, ui, pending, timers, storage, advance:ms=>clock+=ms };
}

function assertCleared($){
  assert.equal($('fantasyDecisionSave').disabled,true);
  assert.equal($('fantasyDecisionTable').hidden,true);
  assert.equal($('fantasyDecisionTable').rows.length,0);
  for(const id of ['fantasyTransferRisk','fantasyStability','fantasySprintDefault','fantasyKeepNote']){
    assert.equal($(id).hidden,true,id);
  }
}

test('every input clears the comparison before blur and invalidates in-flight data',async()=>{
  const {ui,$,backend}=fixture();
  await ui.openFantasyPicker();
  for(const id of ['fantasyBank','fantasyCurrent','fantasyFree','fantasyHeldBoost','fantasyBudget','fantasyBoost']){
    await ui.refreshFantasyDecision();
    assert.equal($('fantasyDecisionSave').disabled,false,$('fantasyDecisionStatus').textContent);
    assert.equal($('fantasyDecisionTable').rows.length,1);
    $(id).fire('input');
    assertCleared($);
    const pending=ui.refreshFantasyDecision();
    $(id).fire('input');
    await pending;
    assertCleared($);
  }
  let calls=0;
  backend.fantasy_decision=()=>calls++;
  await ui.refreshFantasyDecision(true);
  assert.equal(calls,0);
});

test('an offline refresh revokes the token and leaves historical results alone',async()=>{
  const {ui,$,backend}=fixture();
  await ui.openFantasyPicker();
  $('fantasyDecisionHistory').hidden=false;
  backend.fantasy_decision=async()=>{throw new Error('offline');};
  await ui.refreshFantasyDecision();
  assertCleared($);
  assert.equal($('fantasyDecisionHistory').hidden,false);
  assert.equal($('fantasyDecisionStatus').textContent,'offline');
});

test('a late response cannot overwrite the latest token after switching slots',async()=>{
  const {ui,$,backend,pending}=fixture();
  await ui.openFantasyPicker();
  let finish;
  backend.fantasy_decision=()=>new Promise(resolve=>{finish=resolve;});
  const old=ui.refreshFantasyDecision();
  backend.fantasy_decision=async()=>({...decision,save_token:'second'});
  $('fantasyTeamSlot').value='T2';
  $('fantasyTeamSlot').fire('change');
  await Promise.all(pending);
  finish(decision);
  await old;
  let submitted;
  backend.fantasy_decision=async(plan,token)=>{submitted=[plan.team_slot,token];return decision;};
  await ui.refreshFantasyDecision(true);
  assert.deepEqual(submitted,['T2','second']);
});

test('earliest deadline clears rendered rows and blocks save even when timer is throttled',async()=>{
  for(const expiry of [5000,30000]){
    const {ui,$,backend,advance,timers}=fixture();
    backend.fantasy_decision=async()=>({...decision,quote_expires_at:at(expiry)});
    await ui.openFantasyPicker();
    const deadline=Math.min(expiry,20000);
    advance(deadline);
    if(expiry===5000){
      for(const [fn,delay] of [...timers])if(delay===deadline)fn();
    }
    if(expiry===30000){
      let calls=0;
      backend.fantasy_decision=()=>calls++;
      await ui.refreshFantasyDecision(true);
      assert.equal(calls,0);
    }
    assertCleared($);
  }
});

test('unverifiable prices and wrong weekend never render actionable lineups',async()=>{
  const {ui,$,backend}=fixture();
  await ui.openFantasyPicker();
  for(const patch of [{quote_time:at(1)},{quote_expires_at:null},{readiness:{prices:'stale'}},{weekend:{...weekend,round:8}}]){
    backend.fantasy_decision=async()=>({...decision,...patch});
    await ui.refreshFantasyDecision();
    assertCleared($);
  }
});

test('weekend drafts are scoped and delayed starting-team responses cannot restore old inputs',async()=>{
  const {ui,$,backend,storage}=fixture();
  storage.set('f1sim.fantasy.myTeam',JSON.stringify({team:'OLD'}));
  await ui.openFantasyPicker();
  assert.equal($('fantasyCurrent').value,'');
  $('fantasyBank').value='13';
  $('fantasyBank').fire('input');
  const first=backend.fantasy_starting_team;
  let finish;
  backend.fantasy_starting_team=()=>new Promise(resolve=>{finish=resolve;});
  const delayed=ui.openFantasyPicker();
  backend.fantasy_starting_team=async()=>({weekend:{...weekend,round:8},assets:[],saved:{}});
  await ui.openFantasyPicker();
  finish(await first());
  await delayed;
  assert.equal($('fantasyBank').value,'0');
  backend.fantasy_starting_team=first;
  await ui.openFantasyPicker();
  assert.equal($('fantasyBank').value,'13');
  assert.ok(storage.has('f1sim.fantasy.myTeam'));
});

