// Original parametric open-wheel car. Local forward is -Z and distances are metres.
function theatreCarFactory(T,mirrors) {
  const V=T.Vector3;
  const carbon=0x171b22, black=0x090c11, metal=0x788290;
  const unit=new T.BoxGeometry(), sphere=new T.SphereGeometry(1,20,12);
  const finishes=new Map();
  function surface(colour) {
    if (colour.isMaterial) return colour;
    if (!finishes.has(colour)) {
      const paint=typeof colour==='string';
      finishes.set(colour,new T.MeshStandardMaterial({color:colour,
        metalness:paint ? .36 : colour===metal ? .7 : .14, roughness:paint ? .24 : .54}));
    }
    return finishes.get(colour);
  }
  function mesh(parent,geo,colour,x=0,y=0,z=0) {
    const obj=new T.Mesh(geo,surface(colour));
    obj.position.set(x,y,z);
    obj.castShadow=obj.receiveShadow=true;
    parent.add(obj);
    return obj;
  }
  function block(parent,c,x,y,z,w,h,l,geo=unit) {
    const m=mesh(parent,geo,c,x,y,z);
    m.scale.set(w,h,l);
    return m;
  }
  function tube(parent,c,r,...coords) {
    const curve=new T.CatmullRomCurve3(coords.map(p=>new V(...p)));
    return mesh(parent,new T.TubeGeometry(curve,coords.length===2?1:20,r,8,false),c);
  }
  // Smooth, tapered cross-sections from nose to tail.
  function shell(parent,c,sections) {
    const vertices=[], triangles=[], steps=24;
    sections.forEach(([z,x,y,w,h],i)=>{
      for(let j=0;j<steps;j++) {
        const a=j*2*Math.PI/steps;
        const round=v=>Math.sign(v)*Math.pow(Math.abs(v),.72);
        vertices.push(x+w*round(Math.cos(a)),y+h*round(Math.sin(a)),z);
        const b=i*steps+j, next=i*steps+(j+1)%steps;
        if(i) triangles.push(b-steps,next-steps,b,next-steps,next,b);
      }
    });
    const g=new T.BufferGeometry();
    g.setAttribute('position',new T.Float32BufferAttribute(vertices,3));
    g.setIndex(triangles);
    g.computeVertexNormals();
    return mesh(parent,g,c);
  }
  // Bake fixed details into one draw call per finish. Shared geometry is
  // reused for the entire field, including the tyre and suspension assemblies.
  function bake(group) {
    const batches=new Map();
    for(const m of [...group.children]) {
      if(!m.isMesh || m.material.map || m.material.transparent) continue;
      m.updateMatrix();
      const geometry=m.geometry.index ? m.geometry.toNonIndexed() : m.geometry.clone();
      geometry.applyMatrix4(m.matrix);
      if(!batches.has(m.material)) batches.set(m.material,{position:[],normal:[]});
      const batch=batches.get(m.material);
      for(const name of ['position','normal']) {
        for(const value of geometry.attributes[name].array) batch[name].push(value);
      }
      geometry.dispose();
      group.remove(m);
    }
    for(const [material,batch] of batches) {
      const g=new T.BufferGeometry();
      for(const name of ['position','normal']) g.setAttribute(name,new T.Float32BufferAttribute(batch[name],3));
      mesh(group,g,material);
    }
  }
  function canvasMap(w,h) {
    const c=document.createElement('canvas');
    c.width=w;c.height=h;
    const texture=new T.CanvasTexture(c);
    texture.colorSpace=T.SRGBColorSpace;
    return {ctx:c.getContext('2d'),texture};
  }
  const tread=new T.LatheGeometry([[.205,-.17],[.309,-.17],[.345,-.16],[.36,-.14],[.364,-.105],
    [.365,.105],[.36,.14],[.345,.16],[.309,.17],[.205,.17]].map(p=>new T.Vector2(...p)),48);
  const rubber=new T.MeshStandardMaterial({color:0x24252a,roughness:.8,side:T.DoubleSide});
  const rim=new T.CylinderGeometry(.227,.227,.352,36);
  const ring=new T.TorusGeometry(.294,.009,6,44);
  const tyre=new T.Group();
  mesh(tyre,tread,rubber).rotation.z=Math.PI/2;
  mesh(tyre,rim,carbon).rotation.z=Math.PI/2;
  for(const s of [-1,1]){
    mesh(tyre,ring,0xffd050,s*.171).rotation.y=Math.PI/2;
    block(tyre,metal,s*.18,0,0,.02,.055,.055,sphere);
    for(let k=0;k<10;k++){
      const a=k*Math.PI/5;
      block(tyre,black,s*.177,.14*Math.sin(a),.14*Math.cos(a),.01,.032,.129).rotation.x=-a;
    }
  }
  bake(tyre);
  const contact=canvasMap(128,256);
  const fade=contact.ctx.createRadialGradient(64,128,5,64,128,64);
  fade.addColorStop(0,'#000b');fade.addColorStop(.66,'#0007');fade.addColorStop(1,'#0000');
  contact.ctx.translate(64,128);contact.ctx.scale(1,2);contact.ctx.translate(-64,-128);
  contact.ctx.fillStyle=fade;contact.ctx.fillRect(0,0,128,256);
  const shadow=new T.MeshBasicMaterial({map:contact.texture,transparent:true,depthWrite:false});
  const dash=canvasMap(512,272);
  dash.texture.generateMipmaps=false;
  dash.texture.minFilter=T.LinearFilter;
  let lastDisplay='';
  function screen(r,code) {
    const key=[code,r?.gear,r?.speed,r?.rpm,r?.brake,r?.throttle].join('/');
    if(key===lastDisplay) return;
    lastDisplay=key;
    const g=dash.ctx;
    g.fillStyle='#071117';g.fillRect(0,0,512,272);
    g.textAlign='center';
    for(let i=0;i<16;i++){
      g.fillStyle=i<(r?.rpm||0)/780 ? (i<8?'#43ffad':i<13?'#ff5e49':'#64baff') : '#303846';
      g.fillRect(9+31*i,9,26,16);
    }
    function label(text,x,y,size,colour='#f5f8ff'){
      g.fillStyle=colour;g.font='bold '+size+'px Arial';g.fillText(text,x,y);
    }
    label(r?.gear??'–',94,193,166,'#fbe89e');
    label(r?.speed??'—',344,130,114);
    label('KM/H',344,167,32,'#9ac2da');
    label(code,94,230,32);
    label((r?.rpm??'—')+' RPM',344,222,39);
    g.fillStyle='#36414c';g.fillRect(10,244,492,18);
    g.fillStyle='#ff5443';g.fillRect(252,244,-2.4*(r?.brake||0),18);
    g.fillStyle='#48eda3';g.fillRect(260,244,2.4*(r?.throttle||0),18);
    dash.texture.needsUpdate=true;
  }
  const lcd=new T.MeshBasicMaterial({map:dash.texture,toneMapped:false});
  // shunqi's MCL39 concept. The converted mesh is centred between axles,
  // so each part can be reparented to a steering/spin pivot without scaling.
  function mclaren(driver,team,source) {
    const body=new T.Group(), rear=new T.Group(), wheel=new T.Group(), wheels=[], panes=[];
    body.add(rear,wheel);
    const hubs=new Map();
    for(const front of [true,false]) for(const sign of [-1,1]) {
      const hub=new T.Group(), tyreMesh=new T.Group();
      hub.position.set(sign*(front ? .79 : .801),.36,front?-1.784:1.784);
      body.add(hub);hub.add(tyreMesh);
      hubs.set((front?'front':'rear')+(sign<0?'Left':'Right'),{hub,tyreMesh});
      wheels.push({hub,tyreMesh,front});
      block(tyreMesh,metal,sign*.159,0,0,.035,.064,.064,sphere);
    }
    source.traverse(obj=>{
      if(!obj.isMesh) return;
      // Both cars share the source materials. Keep worn rubber matte in direct sun.
      if(obj.name.endsWith('_tire')){
        obj.material.metalness=0;
        obj.material.roughnessMap=null;
        obj.material.roughness=.84;
        obj.material.normalScale.setScalar(.4);
      }
      const part=obj.clone(false);
      part.castShadow=part.receiveShadow=true;
      const pivot=hubs.get(part.name.split('_')[0]);
      if(pivot){
        part.position.sub(pivot.hub.position);
        (part.name.endsWith('_windlet')?pivot.hub:pivot.tyreMesh).add(part);
      } else body.add(part);
    });
    const contactPatch=mesh(body,new T.PlaneGeometry(3.35,6.4),shadow,0,.025,0);
    contactPatch.rotation.x=-Math.PI/2;
    contactPatch.castShadow=false;
    // Hide only the driver's helmet in eye view, keeping the actual halo
    // and cockpit surround in every camera.
    block(rear,driver.code==='NOR'?0xe9fb44:0xff8037,0,.746,-.223,.13,.149,.15,sphere);
    block(rear,0x141f35,0,.775,-.304,.132,.058,.093,sphere);
    block(rear,carbon,0,.66,-.196,.172,.085,.125,sphere);
    for (const {side,target} of mirrors) {
      const glass=new T.MeshBasicMaterial({map:target.texture});
      const pane=mesh(body,new T.PlaneGeometry(.17,.052),glass,side*.568,.716,-.557);
      pane.castShadow=false;
      pane.rotation.y=-side*.35;
      const uv=pane.geometry.attributes.uv;
      for(let j=0;j<uv.count;j++) uv.setX(j,1-uv.getX(j));
      panes.push(pane);
    }

    // A compact telemetry wheel built for the model's narrow cockpit.
    // Its geometry is original, separate from the licensed chassis.
    wheel.position.set(0,.632,-.57);
    wheel.scale.setScalar(.76);
    block(wheel,black,0,-.019,0,.372,.201,.046);
    block(wheel,carbon,0,-.008,.02,.277,.207,.024);
    mesh(wheel,new T.PlaneGeometry(.224,.119),lcd,0,.016,.035);
    const dial=new T.CylinderGeometry(1,1,1,20);
    function key(x,y,r,c,z=.043) {
      block(wheel,c,x,y,z,r,.012,r,dial).rotation.x=Math.PI/2;
    }
    for (const sign of [-1,1]) {
      tube(wheel,black,.026,[sign*.138,.065,0],[sign*.196,.061,0],[sign*.203,-.004,.012],
        [sign*.189,-.1,.011],[sign*.125,-.105,0]);
      tube(wheel,carbon,.012,[sign*.117,-.106,.008],[sign*.066,-.134,0],[0,-.133,0]);
      block(wheel,metal,sign*.18,-.015,-.046,.036,.123,.008).rotation.z=sign*.12;
      for(let i=0;i<4;i++) {
        const y=.057-i*.043;
        key(sign*.149,y,.017,carbon);
        key(sign*.149,y,.011,(sign<0?[0xe33845,0xe5efef,0x55bca0,0x477acd]:
          [0xe4e648,0x498ce5,0xff7032,0xd5e4ea])[i],.051);
      }
      block(wheel,team,sign*.189,.073,.016,.036,.009,.022).rotation.z=-sign*.29;
    }
    for(let i=-1;i<=1;i++){
      key(i*.079,-.082,.03,[0xa8d9d7,0xffab39,0xad88ef][i+1]);
      key(i*.079,-.082,.024,black,.051);
      block(wheel,0xe8eaf4,i*.079,-.07,.059,.003,.016,.004).rotation.z=i*.4;
    }
    bake(wheel);
    return {body,rear,wheel,wheels,panes,screen,imported:true};
  }


  function make(driver,team,source=null) {
    if(source) return mclaren(driver,team,source);
    const body=new T.Group(), rear=new T.Group(), wheel=new T.Group(), wheels=[], panes=[];
    body.add(rear,wheel);
    const floor=mesh(body,new T.PlaneGeometry(3.35,6.4),shadow,0,.029,0);
    floor.rotation.x=-Math.PI/2;floor.castShadow=false;
    block(body,carbon,0,.106,.32,1.66,.055,3.15);
    for (const s of [-1,1]) {
      block(body,team,s*.828,.149,.225,.022,.041,2.73);
      block(body,carbon,s*.732,.213,.212,.045,.105,1.63).rotation.x=.071;
    }
    shell(body,team,[[-2.57,0,.217,.014,.01],[-2.48,0,.249,.092,.048],[-1.93,0,.345,.115,.093],
      [-1.34,0,.466,.164,.151],[-.84,0,.517,.262,.194],[-.49,0,.464,.323,.213],[.5,0,.415,.32,.24],[1.65,0,.23,.11,.13]]);
    shell(rear,team,[[.12,0,.65,.025,.04],[.29,0,.774,.17,.285],[.52,0,.724,.219,.295],
      [.96,0,.622,.21,.25],[1.45,0,.434,.154,.165],[1.96,0,.34,.086,.08]]);
    block(rear,black,0,.924,.268,.125,.108,.073,sphere);
    block(rear,team,0,1.095,.38,.34,.039,.095);
    block(rear,0xf1f2f3,0,.835,-.016,.158,.184,.163,sphere);
    block(rear,0x172436,0,.87,-.115,.155,.067,.078,sphere);
    block(rear,team,0,.976,-.025,.115,.049,.126,sphere);
    for(const s of [-1,1]) {
      shell(body,team,[[-.41,s*.45,.424,.115,.083],[-.32,s*.51,.446,.287,.161],
        [.07,s*.51,.438,.302,.167],[.49,s*.46,.38,.287,.168],[1.17,s*.31,.276,.193,.123],[1.57,s*.23,.219,.07,.06]]);
      block(body,black,s*.533,.457,-.343,.233,.09,.049,sphere);
      tube(body,team,.061,[s*.325,.62,.43],[s*.312,.699,-.23],[s*.274,.68,-.56],[s*.12,.649,-.91]);
      tube(body,carbon,.033,[s*.304,.69,.19],[s*.295,.707,-.24],[s*.24,.692,-.65]);
      tube(body,carbon,.019,[s*.293,.64,-.42],[s*.562,.753,-.671]);
      const shellAngle=-s*.6;
      block(body,team,s*.592,.762,-.668,.119,.056,.045,sphere).rotation.y=shellAngle;
      const target=mirrors.find(m=>m.side===s)?.target;
      const glass=target ? new T.MeshBasicMaterial({map:target.texture}) :
        new T.MeshStandardMaterial({color:0xc2cdd9,metalness:.94,roughness:.14});
      const pane=mesh(body,new T.CircleGeometry(1,32),glass,s*.566,.762,-.629);
      pane.scale.set(.103,.044,1);
      pane.rotation.y=shellAngle;
      pane.castShadow=false;
      if(target) panes.push(pane);
      if(target) {
        const uv=pane.geometry.attributes.uv;
        for(let j=0;j<uv.count;j++) uv.setX(j,1-uv.getX(j));
      }
      for (const z of [-1.66,1.79]) {
        const hub=new T.Group(), tyreMesh=tyre.clone();
        body.add(hub);hub.add(tyreMesh);
        hub.position.set(s*.826,.365,z);
        wheels.push({hub,tyreMesh,front:z<0});
        for(const h of [.25,.478]) for(const fork of [-.36,.36])
          tube(body,carbon,.019,[s*.074,h+.019,z+fork*.48],[s*.762,h,z]);
        tube(body,metal,.014,[s*.084,.452,z+.25],[s*.74,.235,z]);
      }
      block(body,team,s*.962,.213,-2.315,.031,.27,.534);
      block(body,carbon,s*.94,.1,-2.315,.12,.023,.56);
      block(rear,carbon,s*.581,.775,2.14,.035,.566,.47);
      block(rear,team,s*.591,.887,2.16,.023,.325,.416);
      tube(rear,carbon,.033,[s*.117,.26,1.96],[s*.117,.83,2.08]);
      block(rear,carbon,s*.346,.222,2.09,.018,.213,.456);
    }
    for(let i=0;i<4;i++){
      block(body,i===2?team:carbon,0,.098+i*.044,-2.502+i*.122,1.94,.027,.18).rotation.x=-.18;
      block(rear,carbon,0,.165+i*.02,2.05,1.19,.026,.399).rotation.x=-.18;
    }
    block(rear,carbon,0,.837,2.12,1.16,.058,.364).rotation.x=-.25;
    block(rear,team,0,.964,2.23,1.17,.163,.195);
    block(rear,black,0,.313,2.086,.45,.223,.23);
    block(rear,new T.MeshBasicMaterial({color:0xff3c28}),0,.305,2.205,.078,.139,.019);
    const badge=canvasMap(384,64);
    badge.ctx.fillStyle='#11151b';badge.ctx.fillRect(0,0,384,64);
    badge.ctx.fillStyle='white';badge.ctx.textAlign='center';badge.ctx.font='italic bold 51px Arial';
    badge.ctx.fillText(driver.code+'    '+driver.number,192,52);
    mesh(rear,new T.PlaneGeometry(1.13,.161),new T.MeshBasicMaterial({map:badge.texture}),0,.966,2.331);
    // Halo and controls share the chassis transform. No fixed overlay.
    tube(body,carbon,.026,[-.316,.701,.21],[-.29,1.087,-.12],[-.186,1.202,-.446],
      [0,1.212,-.558],[.186,1.202,-.446],[.29,1.087,-.12],[.316,.701,.21]);
    tube(body,carbon,.016,[0,.678,-.78],[0,.944,-.642],[0,1.207,-.558]);
    wheel.position.set(0,.815,-.423);
    block(wheel,black,0,0,0,.398,.168,.05);
    block(wheel,carbon,0,0,.023,.253,.151,.023);
    mesh(wheel,new T.PlaneGeometry(.227,.123),lcd,0,.005,.036);
    for(const s of [-1,1]) {
      tube(wheel,carbon,.025,[s*.14,.07,0],[s*.204,.066,0],[s*.206,-.07,0],[s*.145,-.079,0]);
      for(let i=0;i<3;i++) {
        block(wheel,[0xee5242,0x51cddd,0xf7bd41][i],s*.151,.051-i*.049,.033,.014,.014,.008,sphere);
      }
      block(wheel,carbon,s*.21,-.017,.018,.038,.077,.051,sphere);
      block(wheel,team,s*.207,-.066,.032,.041,.031,.048,sphere);
      tube(wheel,carbon,.039,[s*.209,-.06,.024],[s*.224,-.129,.069],[s*.23,-.242,.172]);
      tube(wheel,team,.041,[s*.213,-.086,.041],[s*.219,-.109,.054]);
      for(let k=0;k<3;k++) block(wheel,carbon,s*.206,.043-k*.028,.057,.033,.015,.023,sphere);
      block(wheel,carbon,s*.182,.016,.046,.022,.046,.024,sphere).rotation.z=s*.48;
    }
    block(body,carbon,0,.663,-.241,.298,.046,.374,sphere);
    bake(body);bake(rear);bake(wheel);
    return {body,rear,wheel,wheels,panes,screen};
  }
  return make;
}
