// The timing feed often puts both cars on the same line. Plan in session
// time once, so seeking, slow motion and camera changes use identical paths.
function planPassingLines({positions, start, step}) {
  const numbers = Object.keys(positions).filter(n => positions[n]);
  const encounters = [];
  const easeTime = 1.25;
  const clearance = 6.4; // diagonal of a car plus a small margin, in metres
  for (let a=0; a<numbers.length; a++) {
    const left = positions[numbers[a]];
    for (let b=a+1; b<numbers.length; b++) {
      const right = positions[numbers[b]];
      let run;
      for (let i=0; i<Math.min(left.length,right.length)-1; i++) {
        const p=left[i], q=right[i], u=left[i+1], v=right[i+1];
        if (!p || !q || !u || !v) { run=null; continue; }
        // Closest approach over the whole linear segment, including passes
        // that begin and end between two half-second samples.
        const x=q[0]-p[0], y=q[1]-p[1];
        const dx=v[0]-u[0]-x, dy=v[1]-u[1]-y;
        const f=Math.max(0,Math.min(1,-(x*dx+y*dy)/(dx*dx+dy*dy || 1)));
        const rx=x+f*dx, ry=y+f*dy;
        if (rx*rx+ry*ry > (10*clearance)**2) continue;
        const t=start+i*step;
        if (!run || t>run.end+2*easeTime) {
          const fx=u[0]-p[0]+v[0]-q[0], fy=u[1]-p[1]+v[1]-q[1];
          const ahead=x*fx+y*fy>0;
          const lateral=(rx*fy-ry*fx)/(Math.hypot(fx,fy)||1);
          // Prefer a measured side when it is clear. Otherwise the trailing
          // car moves right, leaving the leading car on the reference line.
          run={begin:t, end:t+step, leader:numbers[ahead?b:a], chaser:numbers[ahead?a:b],
            side:Math.abs(lateral)>5 ? Math.sign(lateral)*(ahead?-1:1) : 1};
          encounters.push(run);
        }
        run.end=t+step;
      }
    }
  }

  // Merge a driver's overlapping moves into one continuous manoeuvre. Reserve
  // different lanes for every pair involved, including three-wide traffic.
  const plans=Object.fromEntries(numbers.map(n=>[n,[]]));
  function reserve(n,run,preference) {
    const list=plans[n];
    let move=list.at(-1);
    if (!move || run.begin>move.end+2*easeTime) {
      move={begin:run.begin,end:run.end,preference,neighbours:new Set()};
      list.push(move);
    }
    move.end=Math.max(move.end,run.end);
    return move;
  }
  encounters.sort((a,b)=>a.begin-b.begin);
  const moves=new Set();
  for (const run of encounters) {
    const leader=reserve(run.leader,run,0), chaser=reserve(run.chaser,run,run.side);
    leader.neighbours.add(chaser);
    chaser.neighbours.add(leader);
    moves.add(leader);
    moves.add(chaser);
  }
  for (const move of moves) {
    const occupied=new Set([...move.neighbours].map(m=>m.lane));
    const s=move.preference || 1;
    const choices=move.preference ? [s,-s,0,2*s,-2*s] : [0,1,-1,2,-2];
    move.lane=choices.find(l=>!occupied.has(l)) ?? 0;
  }

  const active=(number,time)=>plans[number]?.find(m=>time>=m.begin-easeTime && time<=m.end+easeTime);
  function offset(number,time,lateral) {
    const move=active(number,time);
    if (!move) return 0;
    const f=Math.min(1,1+Math.min(time-move.begin,move.end-time)/easeTime);
    return (move.lane*3.1-lateral)*f*f*(3-2*f);
  }
  offset.active=active;
  return offset;
}

// Last line of defence at sharp bends and pit entries where track normals
// diverge. Resolve only overlapping oriented chassis, in stable driver order.
// All displacements are render-only and independent of the previous frame.
function separateChassis(cars) {
  const halfLength=2.68, halfWidth=1.06;
  const span=(car,x,z)=>(car.halfLength||halfLength)*Math.abs(car.tangent.x*x+car.tangent.z*z)
    +halfWidth*Math.abs(car.tangent.z*x-car.tangent.x*z);
  for(let pass=0;pass<8;pass++) {
    let changed=false;
    for(let i=0;i<cars.length;i++) for(let j=i+1;j<cars.length;j++) {
      const a=cars[i], b=cars[j];
      const dx=b.p.x-a.p.x, dz=b.p.z-a.p.z;
      if(dx*dx+dz*dz>41) continue;
      let depth=Infinity, pushX=0, pushZ=0;
      for(const {x,z} of [a.tangent,a.right,b.tangent,b.right]) {
        const projected=dx*x+dz*z;
        const overlap=span(a,x,z)+span(b,x,z)-Math.abs(projected);
        if(overlap<depth) {
          depth=overlap;
          const shift=(overlap+.01)*(projected<0 ? -.5 : .5);
          pushX=x*shift;
          pushZ=z*shift;
        }
        if(depth<=0) break;
      }
      if(depth<=0) continue;
      a.p.x-=pushX; a.p.z-=pushZ;
      b.p.x+=pushX; b.p.z+=pushZ;
      changed=true;
    }
    if(!changed) break;
  }
}

if (typeof module!=='undefined' && module.exports) module.exports={planPassingLines,separateChassis};


// FastF1 coordinates are decimetres. World +X is east, -Z is north.
// Build a closed racing line, then offset ribbons in its local frame.
function createCircuit(THREE, canvas, data, colours, quality='balanced',mcl39=null) {
  const T = THREE, V = T.Vector3;
  const renderer = new T.WebGLRenderer({canvas, antialias:true, alpha:true});
  const high=quality==='high', low=quality==='lite';
  renderer.setPixelRatio(Math.min(devicePixelRatio,high?2:low?1:1.35));
  renderer.shadowMap.enabled=!low;
  renderer.shadowMap.type=T.PCFSoftShadowMap;
  renderer.toneMapping=T.ACESFilmicToneMapping;
  renderer.toneMappingExposure=1.03;
  const scene = new T.Scene(), camera = new T.PerspectiveCamera(60, 1, .04, 1600);
  scene.fog = new T.FogExp2(0xd6e2e5, .0029);
  scene.add(new T.HemisphereLight(0xf5f8ff, 0xafa2a0, 1.2));
  const sun = new T.DirectionalLight(0xffefce, 2.1);
  const lightDirection=new V(53,72,-39), overcast=new T.Color(0xa0a7b1);
  sun.castShadow=!low;
  sun.shadow.mapSize.setScalar(high?2048:1024);
  Object.assign(sun.shadow.camera,{left:-45,right:45,top:45,bottom:-45,near:.5,far:190});
  sun.shadow.camera.updateProjectionMatrix();
  sun.shadow.normalBias=.026;
  sun.shadow.bias=-.00017;
  scene.add(sun,sun.target);

  const passingOffset = planPassingLines(data);
  const path = new T.CatmullRomCurve3(data.outline.map((p,i) => new V(p.x/10,data.elevation?.[i]||0,-p.y/10)), true);
  path.arcLengthDivisions = data.outline.length*8;
  const count = Math.ceil(path.getLength()/4);
  const wrap = i => (i % count + count) % count;
  const line = path.getSpacedPoints(count).slice(0,count);
  // Keep passing and nearest-point tests planar. Height and slope are
  // interpolated separately, so hills cannot make a car disappear.
  const heights=line.map(p=>p.y);
  for(const v of line) v.y=0;
  const direction = line.map((_,i) => line[wrap(i+2)].clone().sub(line[wrap(i-2)]).normalize());
  const side = direction.map(d => new V(-d.z,0,d.x));
  function point(i, offset, height) {
    return line[wrap(i)].clone().addScaledVector(side[wrap(i)], offset).setY(heights[wrap(i)]+height);
  }

  // Batch the entire track, fences and kerbs into one vertex-coloured mesh.
  const xyz = [], rgb = [], paint = new T.Color();
  function quad(a,b,c,d,colour) {
    paint.set(colour);
    for (const v of [a,b,c,c,d,a]) {
      xyz.push(v.x,v.y,v.z);
      rgb.push(paint.r,paint.g,paint.b);
    }
  }
  for (let i=0; i<count; i++) {
    const band = (a,b,h,k,col) => quad(point(i,a,h),point(i,b,k),point(i+1,b,k),point(i+1,a,h),col);

    for (const s of [-1,1]) {
      band(7.65*s,7.9*s,.012,.012,0xf9f7ed);
      band(8*s,9.4*s,0,.07,i%2 ? 0xd6483d : 0xeee8da);
      band(9.4*s,11*s,.07,0,0x398374);
      band(11*s,16*s,0,0,0x8c965a);
      band(16*s,16*s,-7,0,0x596245);

      band(16*s,16*s,0,1.12,i%12<6 ? 0x194b55 : 0xe1e6da);
      band(16*s,16*s,1.12,1.24,0xbac3c4);
      for (const h of [1.48,2.1,2.75,3.4]) band(16*s,16*s,h,h+.035,0x61696d);
      if (i%2===0) quad(point(i,16*s,1),point(i,16*s,3.5),point(i,16.12*s,3.5),point(i,16.12*s,1),0x444b55);
    }
  }
  // Sparse fixed track furniture, absent where another part of the circuit passes nearby.
  function clear(v, radius) { return !line.some(p => (p.x-v.x)**2+(p.z-v.z)**2<radius*radius); }
  let seed = 901;
  const rand = () => (seed = seed*16807%2147483647)/2147483647;
  // Continuous track UVs keep the rubber lines tangent through corners.
  const roadXYZ=[],roadUV=[];
  const repeat=Math.max(1,Math.round(count/6));
  for(let i=0;i<count;i++){
    for(const [x,j] of [[-8,i],[8,i],[8,i+1],[8,i+1],[-8,i+1],[-8,i]]) {
      const p=point(j,x,0);
      roadXYZ.push(p.x,p.y,p.z);
      roadUV.push((x+8)/16,j*repeat/count);
    }
  }
  const asphalt=new T.BufferGeometry();
  asphalt.setAttribute('position',new T.Float32BufferAttribute(roadXYZ,3));
  asphalt.setAttribute('uv',new T.Float32BufferAttribute(roadUV,2));
  asphalt.computeVertexNormals();
  const tile=document.createElement('canvas');
  tile.width=tile.height=1024;
  const g=tile.getContext('2d'), pixels=g.createImageData(1024,1024);
  for(let x=0;x<1024;x++) {
    const lane=Math.abs(x-512);
    const wear=14*Math.exp(-(((lane-55)/24)**2))+10*Math.exp(-((lane/160)**2));
    const seam=x%256<2?-9:0;
    const shade=103-wear+seam+rand()*5;
    for(let y=0;y<1024;y++){
      const c=shade+(rand()-.5)*52+Math.sin(y*.061+x*.021)*2;
      const j=(y*1024+x)*4;
      pixels.data[j]=c;pixels.data[j+1]=c+1;pixels.data[j+2]=c+3;pixels.data[j+3]=255;
    }
  }
  g.putImageData(pixels,0,0);
  for(let i=0;i<15000;i++){
    g.fillStyle=rand()>.45?'#16151977':'#dfd6bf49';
    const x=rand()*180;
    g.fillRect(rand()>.5?x:1024-x,rand()*1024,rand()*3,rand()*4);
  }
  for(let i=0;i<26;i++){
    const x=285+rand()*400;
    g.fillStyle='#14151a0c';
    g.fillRect(x,rand()*620,rand()*13,rand()*390);
  }
  const surface=new T.CanvasTexture(tile);
  surface.wrapT=surface.wrapS=T.RepeatWrapping;
  surface.colorSpace=T.SRGBColorSpace;
  surface.anisotropy=Math.min(8,renderer.capabilities.getMaxAnisotropy());
  const road=new T.Mesh(asphalt,new T.MeshStandardMaterial({
    map:surface,roughness:.86,side:T.DoubleSide,polygonOffset:true,polygonOffsetFactor:1,polygonOffsetUnits:1
  }));
  road.receiveShadow=true;
  scene.add(road);

  // Noise and directional daylight are generated locally for offline replay.
  const skyCanvas=document.createElement('canvas');
  skyCanvas.width=1024;skyCanvas.height=512;
  const skyCtx=skyCanvas.getContext('2d'), gradient=skyCtx.createLinearGradient(0,0,0,512);
  for(const [stop,colour] of [[0,'#396fa6'],[.4,'#85bce3'],[.49,'#dae5eb'],[.502,'#b4c0b5'],[.52,'#78856b'],[1,'#56585a']])
    gradient.addColorStop(stop,colour);
  skyCtx.fillStyle=gradient;skyCtx.fillRect(0,0,1024,512);
  for(let i=0;i<42;i++){
    const x=rand()*1024,y=120+rand()*120;
    for(let j=0;j<36;j++){
      const a=x+rand()*100,b=y+rand()*13;
      const cloud=skyCtx.createRadialGradient(a,b,0,a,b,4+rand()*16);
      cloud.addColorStop(0,'#ffffff25');cloud.addColorStop(1,'#ffffff00');
      skyCtx.fillStyle=cloud;skyCtx.fillRect(a-20,b-20,40,40);
    }
  }
  const sky=new T.CanvasTexture(skyCanvas);
  sky.mapping=T.EquirectangularReflectionMapping;
  sky.colorSpace=T.SRGBColorSpace;
  scene.background=sky;
  if(!low) scene.environment=sky;

  const drops=[];
  for(let i=0;i<2100;i++){
    const x=rand()*36-18,y=rand()*18,z=rand()*36-18;
    drops.push(x,y,z,x+.04,y-.36,z+.02);
  }
  const rainGeo=new T.BufferGeometry();
  rainGeo.setAttribute('position',new T.Float32BufferAttribute(drops,3));
  const rain=new T.LineSegments(rainGeo,new T.LineBasicMaterial({color:0xe4efff,opacity:.28,transparent:true,depthWrite:false}));
  scene.add(rain);
  const sprayData=new Float32Array(data.drivers.length*100*3);
  const sprayGeometry=new T.BufferGeometry();
  sprayGeometry.setAttribute('position',new T.BufferAttribute(sprayData,3));
  const mist=document.createElement('canvas');
  mist.width=mist.height=64;
  const brush=mist.getContext('2d');
  const haze=brush.createRadialGradient(32,32,0,32,32,32);
  haze.addColorStop(0,'#fff');haze.addColorStop(1,'#fff0');
  brush.fillStyle=haze;brush.fillRect(0,0,64,64);
  const spray=new T.Points(sprayGeometry,new T.PointsMaterial({
    color:0xe3efff,map:new T.CanvasTexture(mist),transparent:true,opacity:.17,depthWrite:false,size:.92
  }));
  spray.frustumCulled=false;
  scene.add(spray);
  function updateSpray(visible,time) {
    spray.visible=rain.visible && !low;
    if(!spray.visible) return;
    let cursor=0;
    for(const {p,tangent,right,speed} of visible) {
      if(speed<12) continue;
      const trail=Math.min(16,speed*.22);
      for(let j=0;j<100;j++){
        const age=(time*2+j*.618)%1;
        const x=(j%2 ? .8 : -.8)+Math.sin(j*51)*age*1.5;
        const z=2+age*trail;
        sprayData[cursor++]=p.x-z*tangent.x+x*right.x;
        sprayData[cursor++]=p.y+.22+age*(1+Math.sin(j*18))*.94;
        sprayData[cursor++]=p.z-z*tangent.z+x*right.z;
      }
    }
    sprayGeometry.setDrawRange(0,cursor/3);
    sprayGeometry.attributes.position.needsUpdate=true;
  }
  const weather=(data.weather||[]).slice().sort((a,b)=>a.t-b.t);
  function lighting(p,time) {
    const sample=weather.findLast(w=>w.t<=time);
    const wet=!!sample?.rain && time-sample.t<180;
    scene.background=wet?overcast:sky;
    scene.fog.density=wet ? .006 : .00235;
    sun.intensity=wet ? .6 : 2.55;
    sun.target.position.copy(p);
    sun.position.copy(p).add(lightDirection);
    rain.visible=wet;
    if(wet){
      rain.position.copy(p).y-=time*16%9;
      rain.rotation.y=Math.floor(time*16/9)*1.74;
    }
    road.material.roughness=wet ? .31 : .86;
    road.material.color.setScalar(wet ? .53 : 1);
  }


  const trees = [];
  for (let i=0;i<count;i+=2) for (const s of [-1,1]) {
    const p = point(i,s*(22+rand()*31),0);
    if (!clear(p,18) || (i%200<18 && s===(i%400<200?-1:1))) continue;
    if(data.event==='Italian Grand Prix' && s>0 && (i<101 || i>count-35)) continue;
    const h = 6+rand()*13;
    trees.push({p,h});
  }
  // Interlocking clusters on a pair of crossed, alpha-tested canopies.
  // Build the leaf texture once rather than issuing draw calls per branch.
  const leaves=document.createElement('canvas');
  leaves.width=leaves.height=512;
  const leaf=leaves.getContext('2d');
  for(let i=0;i<135;i++) {
    const a=rand()*Math.PI*2, r=Math.sqrt(rand());
    const x=256+Math.cos(a)*r*185, y=248+Math.sin(a)*r*178;
    leaf.strokeStyle='#423b29';leaf.lineWidth=4;
    leaf.beginPath();leaf.moveTo(256,493);leaf.quadraticCurveTo(250,320,x,y);leaf.stroke();
    for(let j=0;j<180;j++) {
      const b=rand()*Math.PI*2, radius=Math.sqrt(rand())*57;
      const tone=20+rand()*21+(330-y)*.05-Math.sin(b)*9;
      leaf.fillStyle='hsl('+(79+rand()*27)+' 39% '+tone+'%)';
      leaf.beginPath();
      leaf.ellipse(x+Math.cos(b)*radius,y+Math.sin(b)*radius,3+rand()*8,2+rand()*5,b,0,Math.PI*2);
      leaf.fill();
    }
  }
  const canopyMap=new T.CanvasTexture(leaves);
  canopyMap.colorSpace=T.SRGBColorSpace;
  const canopy=new T.InstancedMesh(new T.PlaneGeometry(),new T.MeshBasicMaterial({
    map:canopyMap,side:T.DoubleSide,alphaTest:.4}),trees.length*2);
  const trunk=new T.InstancedMesh(new T.CylinderGeometry(.12,.33,1,7),
    new T.MeshLambertMaterial({color:0x675441}),trees.length);
  trees.forEach(({p,h},i)=>{
    trunk.setMatrixAt(i,new T.Matrix4().makeScale(1,h*.85,1).setPosition(p.x,p.y+h*.25-1,p.z));
    for(let j=0;j<2;j++){
      const transform=new T.Matrix4().makeRotationY(i*1.74+j*Math.PI/2);
      transform.scale(new V(h*(.58+rand()*.44),h*.93,1));
      canopy.setMatrixAt(i*2+j,transform.setPosition(p.x,p.y+h*.61-1,p.z));
      canopy.setColorAt(i*2+j,new T.Color().setScalar(.56+rand()*.6));
    }
  });
  canopy.castShadow=trunk.castShadow=!low;
  scene.add(trunk,canopy);

  // Monza's long straight has a dedicated pit-side facade and grid boxes.
  // Its placement follows the reference lap, with illustrative architecture.
  if(data.event==='Italian Grand Prix') {
    for(let i=-34;i<100;i++) {
      const wall=(x,a,b,colour)=>quad(point(i,x,a),point(i+1,x,a),point(i+1,x,b),point(i,x,b),colour);
      wall(30,0,3.9,i%2?0x243040:0x344354);
      wall(30,3.9,4.6,0xe9e8e1);
      wall(30,4.6,7.4,0x344653);
      wall(30,7.4,8.1,0xd7dbd9);
      wall(30,8.1,10.8,0x364458);
      wall(30,10.8,11.5,0xc9d1d2);
      wall(30,11.5,12,i%9<3?0x168355:i%9<6?0xf0f3ee:0xc93e35);
      for(const h of [4.6,8.1,12]) {
        quad(point(i,28,h),point(i,38,h),point(i+1,38,h),point(i+1,28,h),0xaab3b9);
      }
      quad(point(i,29,0),point(i,29,12),point(i,30,12),point(i,30,0),0x99a0a3);
      if(i>=10 && i<=85 && i%2===0) {
        const x=i%4===0?3:-3;
        const at=(offset,d)=>point(i,x+offset,.021).addScaledVector(direction[wrap(i)],d);
        quad(at(-1.3,0),at(1.3,0),at(1.3,.12),at(-1.3,.12),0xe6e5df);
        for(const s of [-1,1]) quad(at(1.3*s,0),at(1.2*s,0),at(1.2*s,-1.7),at(1.3*s,-1.7),0xe6e5df);
      }
    }
  }

  for (let i=0;i<count;i+=200) {
    const j = i+1;
    quad(point(i,-16,5.8),point(i,16,5.8),point(i,16,8),point(i,-16,8),0x1a273e);
    quad(point(i,-16,5.8),point(i,16,5.8),point(j,16,5.8),point(j,-16,5.8),0x364458);
    for(const s of [-1,1]) quad(point(i,s*15,0),point(i,s*15.5,0),point(i,s*15.5,8),point(i,s*15,8),0x45495a);
    for(let k=-5;k<5;k++) {
      const mark=(x,y)=>point(i,x,y).addScaledVector(direction[i],-.05);
      quad(mark(k*1.2,6.25),mark(k*1.2+.7,6.25),mark(k*1.2+1.2,7.55),mark(k*1.2+.5,7.55),k<0?0xf95641:0xf4f1ec);
    }
  }
  // Short covered grandstands, with tiered seating and crowd colours.
  for (let i=0;i<count-14;i+=200) {
    const s=i%400===0?-1:1;
    if(data.event==="Italian Grand Prix" && i>count-50) continue;
    if(![0,6,13].every(j=>clear(point(i+j,s*25,0),19))) continue;
    const seats=[0x3e4858,0x8096a2,0xb65440,0x283348,0xf4ede9,0x627ea6];
    for(let j=i;j<i+13;j++) {
      const at=(u,x,y)=>point(j,s*x,y).lerp(point(j+1,s*x,y),u);
      for(let k=0;k<10;k++) {
        const h=1.2+k*.65, x=19+k;
        quad(at(0,x,h),at(1,x,h),at(1,x+1,h+.65),at(0,x+1,h+.65),0x586070);
        for(let m=0;m<6;m++) {
          const u=m/6, v=u+.128, top=h+.7+rand()*.6;
          quad(at(u,x,h),at(v,x,h),at(v,x,top),at(u,x,top),seats[Math.floor(rand()*seats.length)]);
        }
      }
      quad(at(0,18,11),at(1,18,11),at(1,30,10),at(0,30,10),0x3f4754);
      quad(at(0,18,11),at(1,18,11),at(1,18,11.5),at(0,18,11.5),0xe2e7ec);
      if(j%3===0) quad(at(0,20,0),at(.065,20,0),at(.065,20,11),at(0,20,11),0xb0b3b8);
    }
  }
  const track = new T.BufferGeometry();
  track.setAttribute('position',new T.Float32BufferAttribute(xyz,3));
  track.setAttribute('color',new T.Float32BufferAttribute(rgb,3));
  track.computeVertexNormals();
  const furniture=new T.Mesh(track,new T.MeshLambertMaterial({vertexColors:true,side:T.DoubleSide}));
  furniture.receiveShadow=true;
  furniture.castShadow=!low;
  scene.add(furniture);
  // One continuous terrain surface instead of wide overlapping ribbons on
  // stacked sections. Keep every vertex near a road below its lowest deck.
  const bounds=new T.Box3().setFromPoints(line).expandByScalar(150);
  const size=bounds.getSize(new V());
  const step=Math.max(10,size.x/360,size.z/360);
  const nx=Math.ceil(size.x/step), nz=Math.ceil(size.z/step);
  const terrain=new T.PlaneGeometry(nx*step,nz*step,nx,nz);
  terrain.rotateX(-Math.PI/2);
  terrain.translate(bounds.min.x+nx*step/2,0,bounds.min.z+nz*step/2);
  const ground=terrain.attributes.position, bottom=Math.min(...heights)-4;
  const levels=new Float32Array(ground.count).fill(Infinity);
  const nearest=new Float32Array(ground.count).fill(Infinity);
  const radius=Math.ceil(100/step);
  line.forEach((v,i)=>{
    if(i%2) return;
    const cx=Math.floor((v.x-bounds.min.x)/step), cz=Math.floor((v.z-bounds.min.z)/step);
    for(let x=cx-radius;x<=cx+radius;x++) for(let z=cz-radius;z<=cz+radius;z++){
      const index=z*(nx+1)+x;
      const d2=(ground.getX(index)-v.x)**2+(ground.getZ(index)-v.z)**2;
      if(d2>10000) continue;
      nearest[index]=Math.min(nearest[index],d2);
      const h=heights[i]-2+Math.max(0,Math.sqrt(d2)-30)*.14;
      levels[index]=Math.min(levels[index],h);
    }
  });
  levels.forEach((y,i)=>{
    const fade=Math.min(1,Math.max(0,(100-Math.sqrt(nearest[i]))/45));
    ground.setY(i,fade ? bottom+(y-bottom)*fade : bottom);
  });
  terrain.computeVertexNormals();
  const grass=new T.Mesh(terrain,new T.MeshLambertMaterial({color:0x72804c}));
  grass.receiveShadow=true;
  scene.add(grass);

  const mirrorCamera=new T.PerspectiveCamera(32,2.65,.15,320);
  const mirrors=high ? [-1,1].map(side=>({side,target:new T.WebGLRenderTarget(320,120)})) : [];
  const cars={}, makeCar=theatreCarFactory(T,mirrors);
  for (const d of data.drivers) {
    const car=makeCar(d,colours[d.number].colour,/mclaren/i.test(d.team)?mcl39:null);
    cars[d.number]=car;
    scene.add(car.body);
  }
  // Use the track tangent at low speed. A wider chord damps noisy GPS heading.
  function locate(p) {
    let index=0, best=Infinity;
    for(let i=0;i<count;i++){
      const dist=line[i].distanceToSquared(p);
      if(dist<best){best=dist;index=i;}
    }
    const delta=p.clone().sub(line[index]), along=delta.dot(direction[index])/4;
    const tangent=direction[index].clone().lerp(direction[wrap(index+Math.sign(along))],Math.min(1,Math.abs(along))).normalize();
    const height=heights[index]+(heights[wrap(index+Math.sign(along))]-heights[index])*Math.min(1,Math.abs(along));
    const slope=(heights[wrap(index+2)]-heights[wrap(index-2)])/16;
    const a=direction[wrap(index-2)], b=direction[wrap(index+2)];
    const bend=(a.z*b.x-a.x*b.z)/16;
    return {height,slope,bend,tangent,index,distance:Math.sqrt(best),lateral:delta.dot(side[index])};
  }
  const vector = p => new V(p[0]/10,0,-p[1]/10);
  function movedPoint(n,time,pos) {
    const p=vector(pos);
    if(!passingOffset.active(n,time)) return p;
    const {tangent,lateral}=locate(p);
    return p.addScaledVector(new V(-tangent.z,0,tangent.x),passingOffset(n,time,lateral));
  }
  function draw(mode,number,time,sample,reading=null) {
    const width=canvas.clientWidth,height=canvas.clientHeight;
    if (!width || !height) return;
    if (Math.floor(width*renderer.getPixelRatio())!==canvas.width || Math.floor(height*renderer.getPixelRatio())!==canvas.height)
      renderer.setSize(width,height,false);
    let focus;
    const visible=[];
    for(const [n,{body,rear}] of Object.entries(cars)) {
      const pos=sample(n,time);
      body.visible=!!pos;
      if (!pos) continue;
      const p=vector(pos), {tangent,distance,index,lateral,height,slope,bend}=locate(p);
      body.visible=distance<12;
      if(!body.visible) continue;
      const lateralMove=passingOffset(n,time,lateral);
      const right=new V(-tangent.z,0,tangent.x);
      p.addScaledVector(right,lateralMove);
      const before=sample(n,time-.24), after=sample(n,time+.24);
      let speed=0;
      if (before && after) {
        // Point the car along the animated line, including its lateral
        // motion. A raw heading would slide across the road at pit entry.
        const travel=movedPoint(n,time+.24,after).sub(movedPoint(n,time-.24,before));
        speed=travel.length()/.48;
        if(travel.length()>4 && travel.normalize().dot(tangent)>.65) tangent.lerp(travel,.65).normalize();
      }
      visible.push({body,p,tangent,speed,halfLength:cars[n].imported?2.96:2.68,right:new V(-tangent.z,0,tangent.x)});
      p.y=height;
      body.rotation.set(Math.atan(slope),Math.atan2(-tangent.x,-tangent.z),0,'YXZ');
      const onboard=n===number && mode==='cockpit';
      rear.visible=!onboard;
      const car=cars[n];
      car.wheel.visible=onboard;
      for(const pane of car.panes) pane.visible=onboard;
      const steer=Math.max(-.46,Math.min(.46,Math.atan(3.45*bend)));
      car.wheel.rotation.z=steer*2.7;
      const spin=(index*4+p.clone().sub(line[index]).dot(direction[index]))/.365;
      for(const {hub,tyreMesh,front} of car.wheels) {
        hub.rotation.y=front?steer:0;
        tyreMesh.rotation.x=-spin;
      }
      if(n===number) {
        focus={p,tangent,index,slope,bend};
        if(onboard) car.screen(reading,data.drivers.find(d=>d.number===n).code);
      }
    }
    separateChassis(visible);
    for(const {body,p} of visible) body.position.copy(p);
    if(!focus) return false;
    const {p,tangent,index,slope,bend}=focus;
    const imported=cars[number].imported;
    lighting(p,time);
    updateSpray(visible,time);
    camera.up.set(0,1,0);
    camera.aspect=width/height;
    if(mode==='trackside') {
      // Fixed elevated mounts every ~100 m, panning as the subject passes.
      const mount=wrap(Math.floor(index/25)*25+19);
      camera.position.copy(point(mount,14,5));
      camera.fov=32;
      camera.lookAt(p.x,p.y+.6,p.z);
    } else {
      const [back,up,pitch,fov] = {
        cockpit:imported?[-.082,.779,.15,72]:[.055,1.045,.17,67],
        pod:imported?[.14,1.25,.257,66]:[.84,1.52,.23,65],
        chase:[8.5,3.2,.23,55],aerial:[28,38,1.08,53]
      }[mode];
      camera.fov=fov;
      const onboard=mode==='cockpit' || mode==='pod';
      const vibration=onboard && !low ? Math.min(1,(reading?.speed||0)/240)*.0014*Math.sin(time*51) : 0;
      const decel=onboard && reading?.brake && !low ? .012 : 0;
      const lean=onboard?Math.max(-.03,Math.min(.03,bend*1.6)):0;
      camera.position.copy(p).addScaledVector(tangent,-back).setY(p.y+up-back*slope+vibration);
      camera.position.addScaledVector(new V(-tangent.z,0,tangent.x),lean);
      camera.lookAt(camera.position.clone().add(tangent).setY(camera.position.y+slope-pitch-decel));
      camera.rotateZ(-lean*.5);
    }
    camera.updateProjectionMatrix();

    if(mode==='cockpit' && high) {
      // Render from the mirror stalks, hiding the host car to avoid feedback.
      const host=cars[number].body;
      host.visible=false;
      renderer.shadowMap.autoUpdate=false;
      for(const {side,target} of mirrors) {
        const across=new V(-tangent.z,0,tangent.x);
        mirrorCamera.position.copy(p).addScaledVector(across,side*.62).addScaledVector(tangent,.65);
        mirrorCamera.position.y+=imported ? .72 : .79;
        mirrorCamera.lookAt(mirrorCamera.position.clone().sub(tangent)
          .addScaledVector(across,side*.24).setY(mirrorCamera.position.y-slope-.035));
        renderer.setRenderTarget(target);
        renderer.render(scene,mirrorCamera);
      }
      renderer.setRenderTarget(null);
      renderer.shadowMap.autoUpdate=true;
      host.visible=true;
    }
    renderer.render(scene,camera);
    return true;
  }
  function dispose() {
    for(const {target} of mirrors) target.dispose();
    const resources=new Set([sky,sun.shadow]);
    scene.traverse(obj=>{
      if(obj.isInstancedMesh) resources.add(obj);
      if(obj.geometry) resources.add(obj.geometry);
      for(const key of ['map','normalMap','metalnessMap','roughnessMap','aoMap']) {
        if(obj.material?.[key]) resources.add(obj.material[key]);
      }
      if(obj.material) resources.add(obj.material);
    });
    resources.forEach(r=>r.dispose());
    // Preset and session changes reuse the canvas and its WebGL context.
    // Reset unpack flags left by canvas textures before Three creates its
    // placeholder 3D textures for the next renderer.
    const gl=renderer.getContext();
    if(!gl.isContextLost()) {
      renderer.resetState();
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL,false);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,false);
    }
    renderer.dispose();
  }
  return {draw,dispose,imported:number=>Boolean(cars[number]?.imported)};
}
