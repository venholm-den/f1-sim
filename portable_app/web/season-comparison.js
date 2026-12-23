(() => {
  const byId = id => document.getElementById(id);
  const button = byId('seasonStudyToggle');
  const body = byId('seasonStudyBody');
  const status = byId('seasonStudyStatus');
  const fmt = value => value.toLocaleString('en-GB');
  const signed = value => (value > 0 ? '+' : '') + fmt(value);
  const total = path => path.reduce((sum, row) => sum + row[0], 0);
  const metric = {qualifying:'Qualifying · positions',finish:'Classified finish · positions',
    dnf:'Retirement · Brier',constructor:'Constructor · points'};
  const chip = name => name ? name.replaceAll('_',' ') : '—';

  function table(headers, rows) {
    const cells = (values, tag) => values.map(v => '<'+tag+'>'+escapeHtml(String(v))+'</'+tag+'>').join('');
    return '<div class="table-wrap"><table><thead><tr>'+cells(headers,'th')+'</tr></thead><tbody>'+
      rows.map(row=>'<tr>'+cells(row,'td')+'</tr>').join('')+'</tbody></table></div>';
  }

  function prospective(live) {
    if (live.status === 'pending') return '<p>No scored 2027 weekends yet. Synthetic trials are excluded.</p>';
    if (live.status !== 'verified') return '<p>Evidence check failed. Inspect the 2027 snapshot and result pairs before using these scores.</p>';
    return '<p>'+fmt(live.rounds)+' verified weekends. Sprint scores are a subset of the weekend totals.</p>'+
      table(['Market','Scope','Assets scored','Mean absolute error','Bias'],live.scores.map(s=>
        [s.market,s.scope,s.n,s.mae.toFixed(2),s.bias.toFixed(2)]));
  }

  function draw(data) {
    const season = byId('scYear').value;
    const arm = byId('scStrategy').value;
    const pool = byId('scRoster');
    pool.disabled = season !== '2026';
    if (pool.disabled) pool.value = '';
    const key = season+'_'+byId('scPrice').value+pool.value;
    const path = data.paths[key][arm];
    const base = data.paths[key].local_yield;
    const events = data.events[season];
    const totals = Object.entries(data.paths).filter(([k])=>k.startsWith(season+'_')).map(([,p])=>total(p[arm]));
    const timed = events.filter(e=>e[1]==='timed').length;
    const rows = path.map(([points, used, boost, triple, team],i)=>
      ['R'+(i+1)+' · '+events[i][0],points,signed(points-base[i][0]),chip(used),triple?boost+' / '+triple:boost,team]);
    const diff = total(path)-total(base);
    const cards = [['Fantasy points',fmt(total(path))],['vs value draft',signed(diff)],
      ['Scenario range',fmt(Math.min(...totals))+' – '+fmt(Math.max(...totals))],['Timed forecasts',timed+' / '+events.length]];
    byId('scCards').innerHTML = cards.map(([label,value])=>
      '<div><span>'+label+'</span><strong>'+value+'</strong></div>').join('');
    byId('scTiming').innerHTML = events.map(([event,type],i)=>
      '<span data-timing="'+(type==='timed'?'timed':'fallback')+'" title="'+escapeHtml('R'+(i+1)+' '+event+' · '+type)+'"></span>').join('');
    byId('scRounds').innerHTML = table(['Weekend','Points','Δ vs draft','Chip','2× / 3×','Lineup'],rows);
    const errors = data.accuracy.filter(r=>r.year===Number(season));
    byId('scAccuracy').innerHTML = table(['Target','Form','Candidate','Change','Better weekends'],
      errors.map(r=>{
        const precision = r.target==='dnf'?4:2;
        return [metric[r.target],r.baseline.toFixed(precision),r.candidate.toFixed(precision),
          (r.delta>0?'+':'')+r.delta.toFixed(precision),r.wins+' / '+r.rounds];
      }));
    byId('scMiss').textContent = season==='2026'?'Retirement results exclude Mexico and Abu Dhabi because the race archives were missing.':'';
  }

  function render(data) {
    body.innerHTML = `
      <div class="sc-controls">
        <label>Strategy<select id="scStrategy"></select></label>
        <label>Season<select id="scYear"><option>2026</option><option>2025</option><option>2024</option></select></label>
        <label>Inactive sale price<select id="scPrice"><option value="original">Last active</option><option value="archive">Archived listing</option><option value="continuity">Last price + change</option></select></label>
        <label>Roster<select id="scRoster"><option value="">Historical</option><option value="_shared">Exclude HIR at R19</option></select></label>
      </div>
      <div id="scCards" aria-live="polite"></div>
      <div id="scTiming" aria-hidden="true"></div>
      <p class="footnote">Blue shows timed forecasts. Grey shows reconstructed rounds. The range spans the available price and roster assumptions for this season. It is not a confidence interval.</p>
      <details><summary>Weekend scores and lineups</summary><div id="scRounds"></div></details>
      <h4>Pre-weekend forecast errors</h4>
      <p class="footnote">Lower is better. This separate experiment compares a five-weekend form baseline with a candidate using team or market information. Only the season filter applies.</p>
      <div id="scAccuracy"></div><p class="footnote" id="scMiss"></p>
      <h4>2027 · Independent Fantasy scoring</h4>
      <div id="scTrials">${prospective(data.live)}</div>`;
    for(const [key,name] of Object.entries(data.labels)) byId('scStrategy').add(new Option(name,key));
    body.querySelectorAll('select').forEach(select=>select.addEventListener('change',()=>draw(data)));
    draw(data);
  }

  button.addEventListener('click', async () => {
    if (!body.hidden) {
      body.hidden=true;
      button.setAttribute('aria-expanded','false');
      button.textContent='Explore seasons';
      return;
    }
    button.disabled=true;
    status.textContent='Checking historical comparisons and local 2027 evidence…';
    try {
      render(await api().season_comparison());
      status.textContent='Historical replay · Research only. Your team and live models are unchanged.';
      body.hidden=false;
      button.setAttribute('aria-expanded','true');
      button.textContent='Hide seasons';
    } catch {
      body.replaceChildren();
      status.textContent='Season comparison unavailable. Check the bundled research data and retry.';
    } finally {
      button.disabled=false;
    }
  });
})();