// Proximity is only an index into the recording, never proof of an overtake.
// Require the cars to travel in a similar direction and remain close for 3 s.
function closeRuns(data,number) {
  const own=data.positions[number], runs=[];
  if(!own) return runs;
  const span=Math.ceil(1/data.step);
  function movingTogether(a,b,c,d) {
    if(!a || !b || !c || !d) return false;
    const dx=b[0]-a[0], dy=b[1]-a[1], ux=d[0]-c[0], uy=d[1]-c[1];
    const speed=Math.hypot(dx,dy), other=Math.hypot(ux,uy);
    return speed>150 && other>150 && speed<1100 && other<1100 && dx*ux+dy*uy>.75*speed*other;
  }
  for(const [rival,frames] of Object.entries(data.positions)) {
    if(rival===number || !frames) continue;
    let begin=null,closest=null;
    for(let i=span;i<=own.length;i++) {
      const a=own[i], b=frames[i];
      const metres=a && b ? Math.hypot(a[0]-b[0],a[1]-b[1])/10 : Infinity;
      if(metres<=35 && movingTogether(own[i-span],a,frames[i-span],b)) {
        if(begin===null) begin=i;
        if(!closest || metres<closest.metres) closest={metres,t:data.start+i*data.step,rival};
      } else if(begin!==null) {
        if((i-1-begin)*data.step>=3) runs.push(closest);
        begin=closest=null;
      }
    }
  }
  return runs.sort((a,b)=>a.t-b.t);
}

// Lap channels use the driver's lap clock; media and positions use session seconds.
function rideChannels(trace, elapsed) {
  if (!trace || elapsed < trace.time[0]-.3 || elapsed > trace.time.at(-1)+.3) return null;
  elapsed=Math.max(trace.time[0],Math.min(elapsed,trace.time.at(-1)));
  let i=0, j=trace.time.length-1;
  while (j-i>1) {
    const mid=(i+j)>>1;
    if (trace.time[mid]<=elapsed) i=mid;
    else j=mid;
  }
  if (elapsed===trace.time[j]) i=j;
  const dt=trace.time[j]-trace.time[i];
  if (dt>2 && elapsed!==trace.time[i]) return null;
  function value(key,step=false) {
    const a=trace[key]?.[i], b=trace[key]?.[j];
    if (a==null) return null;
    return Math.round(step || !dt || b==null ? a : a+(b-a)*(elapsed-trace.time[i])/dt);
  }
  return {speed:value('speed'),rpm:value('rpm'),gear:value('gear',true),
    throttle:value('throttle'),brake:value('brake',true)};
}

const theatre = (() => {
  const get = id => document.getElementById(id);
  let data, scene, engine, script, modelPromise, baseDriver, cache, videoURL, clips=[], activeClip, radio;
  let battle, moments, indexedDriver;
  let lastTime, lastMode, lastDriver, pending, wanted, loading=false;
  const stage = () => get('rideScreen').closest('.replay-stage');
  const camera = () => get('rideCamera').value;
  const driver = () => replayState.focus || baseDriver;
  const rate = () => Number(get('replaySpeed').value);
  const text = (id,value) => { if(get(id).textContent!==value) get(id).textContent=value; };

  function offerMonza(sessions) {
    const demo=sessions.find(s=>s.year===2025 && s.event==='Italian Grand Prix' && s.session==='R' && s.telemetry);
    get('monzaDemo').hidden=!demo;
    get('monzaDemo').onclick=()=>{
      if (get('replayLoad').disabled) return;
      get('replaySession').value=demo.id;
      safeAction(loadReplay);
    };
  }

  function init() {
    radio = new Audio();
    radio.onerror=()=>text('radioNote','Recording unavailable. Try another clip.');
    get('rideQuality').onchange=()=>{
      scene?.dispose();
      scene=null;
      frame();
    };
    get('rideCamera').onchange=()=>renderReplayFrame(true);
    get('rideCanvas').addEventListener('webglcontextlost',e=>{
      e.preventDefault();
      scene?.dispose();
      scene=null;
      get('rideCamera').value='map';
      text('replayNote','3D graphics interrupted. Showing circuit map.');
      renderReplayFrame(true);
    });
    get('rideDriver').onchange=e=>{
      replayState.focus=e.target.value;
      renderReplayFrame(true);
      applyLapChartFocus();
    };
    get('rideJump').onclick=()=>{
      const frames=data.positions[driver()] || [];
      const i=Math.floor((replayState.t-data.start)/data.step);
      const lap=data.laps[driver()].find(l=>l.start>replayState.t+.5 && l.end && frames[Math.floor((l.start-data.start)/data.step)]);
      const next=frames.findIndex((p,k)=>k>i && p && !frames[k-1]);
      const target=Math.min(lap?.start ?? Infinity,next<0?Infinity:data.start+next*data.step);
      const first=frames.findIndex(Boolean);
      if(first<0) return;
      replayState.t=Math.min(data.end,Number.isFinite(target)?target:data.start+first*data.step);
      renderReplayFrame(true);
    };
    get('rideWide').onclick=()=>expand(!stage().classList.contains('rideWide'));
    document.addEventListener('keydown',e=>{
      if(e.key==='Escape' && stage().classList.contains('rideWide')) {
        expand(false);
        e.stopImmediatePropagation();
      }
    });
    new ResizeObserver(()=>{if(data && !replayState.playing && get('rideScreen').clientWidth) frame();}).observe(get('rideScreen'));
    get('rideSound').onclick=toggleEngine;
    get('rideFile').onchange=e=>{
      const file=e.target.files[0];
      if(!file) return;
      removeVideo();
      videoURL=URL.createObjectURL(file);
      const video=get('rideVideo');
      video.src=videoURL;
      get('rideRemove').disabled=false;
      get('rideCamera').querySelector('[value=video]').disabled=false;
      get('rideCamera').value='video';
      text('videoNote','Playing a local file. Set the offset to align it with the session clock.');
      frame();
    };
    get('rideVideo').onloadedmetadata=()=>frame();
    get('rideVideo').onseeked=()=>{
      if(camera()==='video' && !replayState.playing) syncVideo(replayState.t);
    };
    get('replaySpeed').addEventListener('change',()=>{if(data) frame();});
    get('rideVideo').onerror=()=>text('videoNote','Could not decode this file. Try a browser-compatible MP4 or WebM.');
    get('rideOffset').oninput=()=>frame();
    get('rideRemove').onclick=()=>{removeVideo();frame();};
    get('rideBattles').ontoggle=()=>{if(data) frame();};
    get('rideMoments').onchange=e=>{
      if(!e.target.value) return;
      battle={...moments[Number(e.target.value)],own:driver()};
      rewindBattle();
    };
    get('rideRepeat').onclick=rewindBattle;
    get('rideSwap').onclick=()=>{
      replayState.focus=driver()===battle.own?battle.rival:battle.own;
      renderReplayFrame(true);
      applyLapChartFocus();
    };
    get('radioLoad').onclick=findRadio;
    get('radioMode').onchange=()=>{stopClip();lastTime=null;frame();};
    get('radioClips').onchange=e=>{
      if(!e.target.value) return;
      const clip=clips[Number(e.target.value)];
      replayState.focus=clip.number;
      replayState.t=clip.t;
      get('radioMode').value='driver';
      get('replaySpeed').value='1';
      e.target.value='';
      stopClip();
      lastTime=null;
      if(!replayState.playing) playReplay();
      renderReplayFrame(true);
      applyLapChartFocus();
    };
    document.addEventListener('visibilitychange',()=>{if(document.hidden && data) pauseReplay();});
  }

  function rewindBattle() {
    replayState.t=Math.max(data.start,battle.t-10);
    get('replaySpeed').value='1';
    renderReplayFrame(true);
  }

  function compare(number,t,reading) {
    if(!get('rideBattles').open) return;
    if(indexedDriver!==number) {
      indexedDriver=number;
      moments=closeRuns(data,number);
      const menu=get('rideMoments');
      menu.replaceChildren(new Option(moments.length?'Choose a close run':'No close runs found',''));
      moments.forEach((m,i)=>menu.add(new Option(sessionClock(m.t-data.start)+' · '+replayDriver(number).code+' / '+replayDriver(m.rival).code,String(i))));
      if(battle && ![battle.own,battle.rival].includes(number)) battle=null;
    }
    get('rideSwap').disabled=get('rideRepeat').disabled=!battle;
    if(!battle) {text('rideCompare','');return;}
    const rival=battle.own===number?battle.rival:battle.own;
    const lap=data.laps[rival].find(l=>l.start!=null && l.start<=t && l.end>t);
    let other=null;
    if(lap && data.telemetry && rate()<=4) {
      request(rival,lap);
      other=rideChannels(cache.get(rival+'/'+lap.lap),t-lap.start);
    }
    const a=positionAt(number,t), b=positionAt(rival,t);
    const gap=a && b ? '≈ '+Math.round(Math.hypot(a[0]-b[0],a[1]-b[1])/10)+' m apart' : 'No position';
    const stats=(n,r)=>replayDriver(n).code+'  '+(r?.speed ?? '—')+' km/h'+(r?.brake?'  BRAKE':'');
    text('rideCompare',[stats(number,reading),gap,stats(rival,other)].join('   /   '));
  }

  function expand(on) {
    stage().classList.toggle('rideWide',on);
    get('rideWide').setAttribute('aria-pressed',String(on));
    text('rideWide',on?'Restore':'Expand');
  }

  function load(session) {
    scene?.dispose();
    scene=null;
    data=session;
    cache=new Map();
    indexedDriver=battle=null;
    get('rideBattles').hidden=!data.race || !Object.keys(data.positions).length;
    get('rideBattles').open=false;
    wanted=null;
    clips=[];
    stopClip();
    removeVideo();
    lastTime=lastMode=lastDriver=null;
    get('radioLoad').disabled=false;
    get('radioClips').disabled=true;
    get('radioClips').replaceChildren(new Option('Radio clips',''));
    get('radioMode').value='off';
    text('radioNote','Optional online lookup. Coverage varies by session. Clips play at 1×.');
    const positioned=data.drivers.filter(d=>data.positions[d.number]?.some(Boolean));
    const showcase=data.year===2025 && data.event==='Italian Grand Prix' && data.session==='R'
      && positioned.find(d=>d.code==='NOR' && positionAt(d.number,data.start));
    baseDriver=(showcase || positioned.find(d=>positionAt(d.number,data.start)) || positioned[0] || data.drivers[0]).number;
    const ready=positioned.length && data.outline.length>=20;
    for(const opt of get('rideCamera').options) {
      if (!['map','video'].includes(opt.value)) opt.disabled=!ready;
    }
    get('rideCamera').value=ready?'cockpit':'map';
    get('replaySpeed').value=ready?'1':'16';
    get('rideDriver').replaceChildren(...data.drivers.map(d=>new Option(d.code+' · '+d.team,d.number)));
    get('theatreTools').hidden=get('rideMedia').hidden=false;
    get('rideSound').disabled=!data.telemetry;
    const inset=get('rideInset'), view=replayState.view;
    inset.toggleAttribute('hidden',!ready);
    if(ready) {
      const pad=view.size*.085;
      inset.setAttribute('viewBox',[-pad,-pad,view.width+pad*2,view.height+pad*2].join(' '));
      inset.querySelector('path').setAttribute('d',get('replayTrack').querySelector('path').getAttribute('d'));
      inset.querySelector('circle').setAttribute('r',view.size*.041);
      replayState.focus=baseDriver;
      if(!data.race && !positionAt(baseDriver,data.start)) {
        replayState.t=Math.min(data.end,data.start+data.positions[baseDriver].findIndex(Boolean)*data.step);
      }
    }
  }

  function loadScript(src) {
    return new Promise((resolve,reject)=>{
      const tag=document.createElement('script');
      tag.src=src;
      tag.onload=resolve;
      tag.onerror=reject;
      document.head.append(tag);
    });
  }

  async function readMcLaren() {
    await loadScript('theatre-gltf.js');
    let bytes;
    if(location.protocol==='file:') {
      const raw=atob(await api().replay_mcl39());
      const view=new Uint8Array(raw.length);
      for(let i=0;i<raw.length;i++) view[i]=raw.charCodeAt(i);
      bytes=view.buffer;
    } else {
      const response=await fetch('mcl39.glb');
      if(!response.ok) throw Error('Missing McLaren model');
      bytes=await response.arrayBuffer();
    }
    const {scene:car}=await new window.TheatreGLTFLoader().parseAsync(bytes,'');
    for(const name of ['main_body','halo','frontLeft_front_tire','frontRight_front_tire','rearLeft_rear_tire','rearRight_rear_tire']){
      if(!car.getObjectByName(name)) throw Error('Incomplete McLaren model');
    }
    return car;
  }

  async function build() {
    loading=true;
    const session=data, quality=get('rideQuality').value;
    const current=()=>session===data && quality===get('rideQuality').value && !['map','video'].includes(camera());
    try {
      script??=loadScript('three.min.js');
      await script;
      let model=null;
      if(session.year===2025 && quality!=='lite' && session.drivers.some(d=>/mclaren/i.test(d.team))) {
        try {
          modelPromise??=readMcLaren();
          model=await modelPromise;
        } catch {
          modelPromise=null;
          if(current()) text('replayNote','McLaren asset unavailable. Using the standard car.');
        }
      }
      if(current()) scene=createCircuit(window.THREE,get('rideCanvas'),session,replayState.colours,quality,model);
    } catch {
      if(current()) {
        get('rideCamera').value='map';
        text('replayNote','3D unavailable. Check WebGL support. Circuit map remains available.');
      }
    } finally {
      loading=false;
      frame();
    }
  }


  // One request at a time. Rapid scrubs replace queued work, and old sessions
  // can never populate the new session's cache.
  async function request(number,lap) {
    const key=number+'/'+lap.lap;
    if(cache.has(key)) return;
    wanted={number,lap,key};
    if(pending) return;
    while(wanted) {
      const job=wanted, store=cache;
      wanted=null;
      if(store.has(job.key)) continue;
      pending=job;
      try {
        const result=await api().replay_lap(data.id,job.number,job.lap.lap);
        store.set(job.key,result.trace);
      } catch { store.set(job.key,null); }
      pending=null;
      if(store.size>10) store.delete(store.keys().next().value);
      if(store===cache && !replayState.playing) frame();
    }
  }

  function instruments(number,t,lap) {
    let reading=null;
    if(lap && data.telemetry && rate()<=4) {
      request(number,lap);
      reading=rideChannels(cache.get(number+'/'+lap.lap),t-lap.start);
      if(replayState.playing && lap.end-t<2) {
        const next=data.laps[number].find(l=>l.lap===lap.lap+1 && l.end);
        if(next) request(number,next);
      }
    }
    text('rideSpeed',String(reading?.speed ?? '—'));
    text('rideGear',String(reading?.gear ?? '–'));
    text('rideRPM',reading?.rpm!=null ? reading.rpm+' rpm' : rate()>4?'Select ≤4×':'No reading');
    get('rideThrottle').style.width=(reading?.throttle || 0)+'%';
    get('rideBrake').style.width=(reading?.brake || 0)+'%';
    get('rideRev').style.clipPath='inset(0 '+Math.max(0,100-(reading?.rpm||0)/125)+'% 0 0)';
    return reading;
  }

  function toggleEngine() {
    if(!engine) {
      const ctx=new AudioContext(), gain=ctx.createGain(), filter=ctx.createBiquadFilter();
      const tones=[1,3,6].map(harmonic=>{
        const tone=ctx.createOscillator();
        tone.type=harmonic===3?'sawtooth':'triangle';
        tone.connect(filter);
        tone.start();
        return {tone,harmonic};
      });
      gain.gain.value=0;
      filter.connect(gain).connect(ctx.destination);
      engine={ctx,tones,gain,filter,on:false};
    }
    engine.on=!engine.on;
    if(engine.on) engine.ctx.resume();
    get('rideSound').setAttribute('aria-pressed',String(engine.on));
    text('rideSound',engine.on?'Engine on':'Engine off');
    frame();
  }

  function sound(reading) {
    if(!engine) return;
    const {ctx,gain,tones,filter,on}=engine;
    const now=ctx.currentTime;
    const audible=on && replayState.playing && reading?.rpm>0 && rate()<=2;
    const load=(reading?.throttle || 0)/100;
    gain.gain.setTargetAtTime(audible ? (.018+.029*load)*(radio.paused?1:.24) : 0,now,.029);
    if(!audible) return;
    for(const {tone,harmonic} of tones) tone.frequency.setTargetAtTime(reading.rpm/60*harmonic,now,.04);
    filter.frequency.setTargetAtTime(540+load*1850,now,.04);
  }

  function removeVideo() {
    const video=get('rideVideo');
    if(videoURL) {
      video.pause();
      video.removeAttribute('src');
      video.load();
      URL.revokeObjectURL(videoURL);
      videoURL=null;
    }
    get('rideFile').value='';
    get('rideOffset').value=0;
    get('rideRemove').disabled=true;
    if(camera()==='video') get('rideCamera').value='map';
    get('rideCamera').querySelector('[value=video]').disabled=true;
    text('videoNote','For lights out at 2:15 enter 135. Negative offsets start the clip later. Files stay on this device.');
  }

  function syncVideo(t) {
    const video=get('rideVideo');
    const target=t-data.start+Number(get('rideOffset').value);
    const valid=target>=0 && target<video.duration;
    if(!valid) {video.pause();return video.error?'Unsupported video':video.readyState?'Outside this clip':'Loading video…';}
    const play=replayState.playing && rate()<=4;
    if(!play) video.pause();
    if(Math.abs(video.currentTime-target)>(play ? .18 : .035) && (!video.seeking || !replayState.playing)) {
      video.currentTime=target;
    }
    if(play) {
      video.playbackRate=rate();
      if(video.paused) video.play().catch(()=>text('videoNote','Press play to resume local footage.'));
    }
    return '';
  }

  async function findRadio() {
    const session=data;
    get('radioLoad').disabled=true;
    text('radioNote','Matching UTC timestamps with OpenF1…');
    try {
      const result=await api().replay_radio(session.id);
      if(data!==session) return;
      clips=result;
      clips.forEach((c,i)=>{
        get('radioClips').add(new Option(sessionClock(c.t-data.start)+' · '+replayDriver(c.number).code,String(i)));
        const pin=document.createElement('i');
        pin.className='pin radio';
        pin.style.left=(c.t-data.start)/(data.end-data.start)*100+'%';
        get('replayPins').append(pin);
      });
      get('radioClips').disabled=!clips.length;
      get('radioMode').value=clips.length?'driver':'off';
      text('radioNote',clips.length?clips.length+' selected clips. Choose one to ride onboard at 1×. Timing is approximate.':'No radio clips published for this interval.');
    } catch(error) {
      if(data!==session) return;
      get('radioLoad').disabled=false;
      text('radioNote',error.message || 'Radio unavailable for this session.');
    }
  }

  function stopClip() {
    radio?.pause();
    activeClip=null;
    get('rideCall').hidden=true;
  }

  function syncRadio(t,number) {
    const mode=get('radioMode').value;
    if(lastTime!=null && (t<lastTime || t-lastTime>.6 || (lastDriver!==number && mode==='driver'))) stopClip();
    if(rate()!==1 || mode==='off') {if(activeClip) stopClip();return;}
    if(!replayState.playing) return;
    if(activeClip && radio.readyState>=2 && !radio.ended && !radio.seeking &&
       Math.abs(radio.currentTime-(t-activeClip.t))>.45) {
      radio.currentTime=Math.min(radio.duration,Math.max(0,t-activeClip.t));
    }
    const clip=clips.find(c=>(mode==='all'||c.number===number) && c.t<=t && t-c.t<.34 && c!==activeClip);
    if(clip && (!activeClip || clip.t>activeClip.t)) {
      activeClip=clip;
      radio.src=clip.url;
      text('rideCall','◉  '+replayDriver(clip.number).code+'  /  Team radio');
      radio.play().catch(error=>{if(error.name!=='AbortError' && clip===activeClip) text('radioNote','Clip unavailable. Try another recording.');});
    } else if(activeClip && radio.paused && !radio.ended && !radio.error && t-activeClip.t<radio.duration) {
      radio.play().catch(()=>{});
    }
    get('rideCall').hidden=radio.paused || radio.readyState<2;
  }

  function pause() {
    radio?.pause();
    get('rideVideo')?.pause();
    sound(null);
    if(get('rideCall')) get('rideCall').hidden=true;
    if(state.view!=='replay' && get('rideScreen')) expand(false);
  }

  function frame() {
    if(!data) return;
    const mode=camera(), number=driver(), t=replayState.t;
    const lap=data.laps[number]?.find(l=>l.start!=null && l.start<=t && l.end>t);
    if(number!==lastDriver || mode!==lastMode) {
      get('rideDriver').value=number;
      get('rideQuality').hidden=mode==='map'||mode==='video';
      get('rideJump').disabled=!data.positions[number]?.some(Boolean);
      get('rideScreen').style.setProperty('--team',replayState.colours[number].colour);
      get('rideScreen').dataset.camera=mode;
      get('rideScreen').hidden=mode==='map';
      get('replayTrack').hidden=mode!=='map';
      get('rideVideo').hidden=mode!=='video';
      get('rideCanvas').hidden=mode==='video';
      if(mode!=='video') get('rideVideo').pause();
    }
    syncRadio(t,number);
    lastTime=t;lastMode=mode;lastDriver=number;
    const reading=mode!=='map' || engine?.on || get('rideBattles').open ? instruments(number,t,lap) : null;
    compare(number,t,reading);
    sound(reading);
    const imported=mode!=='map' && mode!=='video' && scene?.imported(number);
    get('rideCredit').hidden=!scene || mode==='map' || mode==='video' ||
      !data.drivers.some(d=>scene.imported(d.number));
    if(mode==='map') return;
    const weather=data.weather?.findLast(w=>w.t<=t);
    const rain=weather?.rain && t-weather.t<180 ? ' · Rain' : '';
    text('rideBadge',replayDriver(number).code+'   /   '+(lap?'Lap '+lap.lap:'Session')+'   ·   '+(mode==='video'?'Local video':(imported?'MCL39 concept':'Reconstruction')+rain));
    const pos=positionAt(number,t);
    const inset=get('rideInset');
    inset.toggleAttribute('hidden',!pos || !data.outline.length || mode==='video');
    if(!inset.hasAttribute('hidden')) {
      const [x,y]=replayState.view.project(pos);
      inset.querySelector('circle').setAttribute('transform','translate('+x+' '+y+')');
    }
    let message='';
    if(mode==='video') message=syncVideo(t);
    else if(!scene) {
      if(!loading) build();
      message='Building circuit…';
    } else if(!scene.draw(mode,number,t,positionAt,reading)) message='No on-track position · choose another driver or jump ahead';
    get('rideGap').hidden=!message;
    text('rideGap',message);
  }
  return {init,offerMonza,load,frame,pause};
})();
if (typeof module!=='undefined' && module.exports) module.exports={rideChannels,closeRuns};
