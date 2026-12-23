const {test} = require('node:test');
const assert = require('node:assert/strict');
const {rideChannels, closeRuns} = require('../portable_app/web/theatre.js');

test('speed and rpm interpolate while gear and brake change at the sample', () => {
  const trace={time:[.1,.5,.9],speed:[0,10,20],rpm:[9000,10000,11000],gear:[1,2,3],brake:[100,0,0]};
  assert.deepEqual(rideChannels(trace,.3),{speed:5,rpm:9500,gear:1,brake:100,throttle:null});
  assert.equal(rideChannels(trace,0).speed,0);
  assert.equal(rideChannels(trace,.5).gear,2);
  assert.equal(rideChannels(trace,.9).gear,3);
  assert.equal(rideChannels(trace,2),null);
  assert.equal(rideChannels({time:[0,8],speed:[40,90]},4),null);
});

test('close runs require sustained movement with aligned direction and continuous positions', () => {
  const path=(offset,speed=200)=>Array.from({length:12},(_,i)=>[offset+speed*i,0]);
  const data={start:300,step:.5,positions:{
    1:path(0),2:path(150),3:path(1000),4:path(1000,-200),5:path(120),6:path(0,0),7:null,
  }};
  data.positions[5][6]=null;
  assert.deepEqual(closeRuns(data,'1'),[{rival:'2',t:301,metres:15}]);
  assert.deepEqual(closeRuns(data,'7'),[]);
});

const {planPassingLines, separateChassis} = require('../portable_app/web/circuit.js');

test('swept pass eases out before crossing, holds side, then rejoins on any seek', () => {
  const positions={1:[[0,0],[300,0]],2:[[-80,0],[380,0]],3:null};
  const original=structuredClone(positions);
  const offset=planPassingLines({positions,start:10,step:.5});
  assert.equal(offset('1',10.25,0),0);
  assert.equal(offset('2',10.25,0),3.1);
  assert.equal(offset('2',8,0),0);
  assert.equal(offset('2',9.375,0),1.55);
  assert.equal(offset('2',11.125,0),1.55);
  assert.equal(offset('2',12,0),0);
  assert.equal(offset('2',10.25,0),3.1);
  assert.deepEqual(positions,original);
});

test('three-wide pass reserves distinct lines and ignores missing positions', () => {
  const positions={1:[[0,0],[300,0]],2:[[-60,0],[360,0]],3:[[-100,0],[400,0]],4:[null,[300,0]]};
  const offset=planPassingLines({positions,start:0,step:.5});
  const lanes=['1','2','3'].map(n=>offset(n,.25,0)).sort((a,b)=>a-b);
  assert.deepEqual(lanes,[-3.1,0,3.1]);
  assert.equal(offset('4',.25,0),0);
});

test('chassis guard separates crossing cars without disturbing a clear third car', () => {
  const car=(x,z)=>({p:{x,z},tangent:{x:1,z:0},right:{x:0,z:1}});
  const a=car(0,0),b=car(1,0),c=car(20,0);
  [b.tangent,b.right]=[b.right,b.tangent];
  separateChassis([a,b,c]);
  assert.ok(b.p.x-a.p.x>=3.74);
  assert.deepEqual(c.p,{x:20,z:0});
});

// The model is git-ignored, so fresh checkouts such as CI do not have it.
const mcl39=require('node:path').join(__dirname,'../portable_app/web/mcl39.glb');
test('McLaren model is self-contained and has four independent wheel pivots', {
  skip:!require('node:fs').existsSync(mcl39)&&'mcl39.glb is not in this checkout',
}, () => {
  const glb=require('node:fs').readFileSync(mcl39);
  assert.equal(glb.toString('ascii',0,4),'glTF');
  assert.equal(glb.readUInt32LE(4),2);
  assert.equal(glb.readUInt32LE(8),glb.length);
  const model=JSON.parse(glb.toString('utf8',20,20+glb.readUInt32LE(12)));
  assert.match(model.asset.copyright,/shunqi.*CC BY 4\.0/);
  assert.ok([...model.buffers,...model.images].every(item=>!item.uri));
  const names=new Set(model.nodes.filter(n=>n.mesh!=null).map(n=>n.name));
  for(const name of ['main_body','halo','frontLeft_front_tire','frontRight_front_tire',
    'rearLeft_rear_tire','rearRight_rear_tire']) assert.ok(names.has(name),name);
});

test('separation includes the longer McLaren nose', () => {
  const car=x=>({p:{x,z:0},tangent:{x:1,z:0},right:{x:0,z:1},halfLength:2.96});
  const a=car(0),b=car(5.8);
  separateChassis([a,b]);
  assert.ok(b.p.x-a.p.x>=5.92);
});

