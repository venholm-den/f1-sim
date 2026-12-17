// Research is a read-only ledger published by the separate local research CLI.
async function refreshResearch() {
  const status = document.getElementById('researchStatus');
  const selector = document.getElementById('researchExperiment');
  const selectedId = selector.value;
  status.textContent = 'Reading published research…';
  const data = await api().research_state();
  selector.replaceChildren(...data.experiments.map(run => new Option(
    `${run.year} ${run.event} /${run.stage} · ${(100 * run.reduction_fraction).toFixed(1)}% reduction · ${run.experiment_id.slice(0, 8)}`,
    run.experiment_id,
  )));
  if (data.experiments.some(item => item.experiment_id === selectedId)) selector.value = selectedId;
  selector.disabled = !data.experiments.length;
  status.textContent = data.experiments.length
    ? 'Finish changes compare the variant to baseline. Negative means forward.'
    : 'Run a research cycle or publish the registry to load experiments here.';
  selector.onchange = () => renderResearch(data, selector.value);
  renderResearch(data, selector.value);
  if (data.prelock) renderPrelockCoverage(data.prelock);
}

function researchNode(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function renderResearch(data, selectedId) {
  const run = data.experiments.find(item => item.experiment_id === selectedId);
  const tbody = document.getElementById('researchDrivers');
  const evidence = document.getElementById('researchEvidence');
  const cohorts = document.getElementById('researchCohorts');
  tbody.replaceChildren();
  evidence.replaceChildren();
  cohorts.replaceChildren();
  const fixed = (value, digits) => `${value > 0 ? '+' : ''}${value.toFixed(digits)}`;

  if (run) {
    const magnitude = Math.max(.001, ...run.comparisons.map(row => Math.abs(row.expected_finish_delta)));
    const rows = [...run.comparisons].sort((a, b) => Math.abs(b.expected_finish_delta) - Math.abs(a.expected_finish_delta));
    for (const row of rows) {
      const tr = researchNode('tr');
      const finish = researchNode('div', undefined, 'research-finish');
      const track = researchNode('span', undefined, 'research-bar');
      track.setAttribute('aria-hidden', 'true');
      const delta = row.expected_finish_delta;
      const width = 50 * Math.abs(delta) / magnitude;
      const mark = researchNode('span', undefined, delta < 0 ? 'gain' : '');
      mark.style.width = `${width}%`;
      mark.style.left = `${delta < 0 ? 50 - width : 50}%`;
      track.append(mark);
      finish.append(track, researchNode('span', fixed(delta, 3)));
      const cell = researchNode('td');
      cell.append(finish);
      tr.append(researchNode('td', row.driver), cell,
        researchNode('td', row.expected_finish_delta_seed_sd?.toFixed(3) ?? '—'),
        researchNode('td', fixed(100 * row.win_probability_delta, 2)),
        researchNode('td', fixed(100 * row.podium_probability_delta, 2)));
      tbody.append(tr);
    }
    const report = data.reports.find(item => item.experiment_id === selectedId);
    evidence.append(researchNode('p', `${run.run_count} runs · cutoff ${run.cutoff}`, 'footnote'));
    if (report) {
      const findings = researchNode('ul');
      for (const line of report.findings) findings.append(researchNode('li', line));
      evidence.append(researchNode('h3', `${report.classification[0].toUpperCase()}${report.classification.slice(1)} report`));
      if (report.author === 'openai_responses_v1') {
        evidence.append(researchNode('p', `${report.model_calls[0].model} proposed a ${report.design.reduction_percent}% reduction.`, 'footnote'),
          researchNode('p', report.design.rationale, 'footnote'));
      }
      evidence.append(findings, researchNode('p', report.limitation, 'footnote'));
    }
    evidence.append(researchNode('p', `Result SHA-256 ${run.result_sha256}`, 'footnote'));
  }
  for (const item of data.cohorts) {
    const panel = researchNode('section', undefined, 'research-cohort');
    const scored = item.comparison.race_count;
    panel.append(researchNode('h3', item.name), researchNode('p',
      `${scored} of ${item.target_races} target races scored · ${item.captures.length} captured`, 'footnote'));
    if (scored) panel.append(researchNode('p', `Mean full-field RPS change ${fixed(item.comparison.mean_deltas.rps, 5)}`));
    if (item.comparison.race_bootstrap_rps_95) {
      panel.append(researchNode('p',
        `95% race bootstrap ${item.comparison.race_bootstrap_rps_95.map(value => fixed(value, 5)).join(' to ')}`, 'footnote'));
    }
    cohorts.append(panel);
  }
  if (!data.cohorts.length) cohorts.append(researchNode('p', 'No prospective cohorts published.', 'footnote'));
}

const prelockExclusionLabels = {
  outside_prospective: 'retrospective or unclassified',
  outside_prelock_stages: 'outside the eligible stages',
  lock_unavailable: 'missing official lock',
  finished_at_or_after_lock: 'finished at or after lock',
  calendar_mismatch: 'event or race start conflicts with the Fantasy calendar',
  invalid_timeline: 'inconsistent timestamps',
  unconfirmed_session: 'completed session data unconfirmed',
  invalid_snapshot: 'snapshot unreadable or failed verification',
  calendar_round_missing: 'round missing from the archived Fantasy calendar',
};

function researchUtc(value) {
  return new Intl.DateTimeFormat(undefined, {
    year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit',
    hourCycle: 'h23', timeZone: 'UTC', timeZoneName: 'short',
  }).format(new Date(value));
}

function renderPrelockCoverage(audit) {
  const view = document.getElementById('view-research');
  const oldPanel = document.getElementById('researchPrelock');
  const panel = researchNode('section', undefined, 'panel research-prelock');
  panel.id = 'researchPrelock';
  const header = researchNode('div', undefined, 'panel-header');
  header.append(researchNode('h2', 'Fantasy pre-lock forecast coverage'));
  panel.append(header);
  if (oldPanel) oldPanel.replaceWith(panel);
  else view.querySelector('.research-layout').before(panel);

  const { weekends, calendar_issues, unmatched, checked_at_utc } = audit;
  const selection = researchNode('select');
  selection.setAttribute('aria-label', 'Fantasy evidence season');
  const seasons = [...new Set(weekends.map(weekend => weekend.season))];
  for (const season of seasons) selection.add(new Option(season, season));
  const previousSeason = oldPanel?.querySelector('select')?.value;
  if (seasons.includes(Number(previousSeason))) selection.value = previousSeason;
  if (seasons.length > 1) header.append(selection);

  const coverage = researchNode('p', undefined, 'footnote');
  const list = researchNode('div', undefined, 'research-prelock-rounds');
  panel.append(coverage, list);
  const notes = [...calendar_issues, ...Object.entries(unmatched).map(([reason, count]) =>
    `${count} archived ${count === 1 ? 'run' : 'runs'} · ${prelockExclusionLabels[reason]}`)];
  if (notes.length) panel.append(researchNode('p', notes.join(' · '), 'footnote'));

  function showSeason() {
    const season = Number(selection.value);
    const rounds = weekends.filter(weekend => weekend.season === season);
    const now = Date.parse(checked_at_utc);
    const completedWindows = rounds.filter(weekend => weekend.lock_utc && Date.parse(weekend.lock_utc) <= now);
    const captured = completedWindows.filter(weekend => Object.keys(weekend.stages).length);
    const fp3 = completedWindows.filter(weekend => !weekend.sprint);
    coverage.textContent = rounds.length
      ? `${season} · ${captured.length}/${completedWindows.length} closed lock windows captured · FP3 in ${fp3.filter(weekend => weekend.stages.FP3).length}/${fp3.length} standard weekends`
      : 'No official Fantasy calendar is available in the configured workspace.';
    list.replaceChildren();
    for (const weekend of rounds) {
      const stages = Object.entries(weekend.stages);
      const locked = weekend.lock_utc && Date.parse(weekend.lock_utc) <= now;
      const status = stages.length ? stages.map(([stage]) => stage).join(' · ') :
        (weekend.lock_utc ? (locked ? 'Capture missing' : 'Awaiting capture') : 'Lock unavailable');
      const details = researchNode('details');
      const title = researchNode('summary');
      title.append(researchNode('strong', `R${weekend.round} ${weekend.event}`),
        researchNode('span', status, stages.length ? 'research-prelock-captured' : 'footnote'));
      details.append(title);
      if (weekend.lock_utc) details.append(researchNode('p',
        `Official Fantasy lock · ${researchUtc(weekend.lock_utc)} · ${weekend.sprint ? 'Sprint weekend' : weekend.lock_session}`, 'footnote'));
      if (stages.length) {
        const runs = researchNode('ul');
        for (const [stage, run] of stages) {
          const minutes = run.seconds_before_lock / 60;
          const margin = minutes < 1 ? '<1 min' : `${Math.floor(minutes)} min`;
          const item = researchNode('li', `${stage} · Frozen ${researchUtc(run.created_at_utc)} · ${margin} before lock`);
          item.append(researchNode('div', `Input cutoff ${researchUtc(run.cutoff_utc)} · ${run.job_id}`, 'footnote'));
          runs.append(item);
        }
        details.append(runs);
      }
      const excluded = Object.entries(weekend.exclusions);
      if (excluded.length) details.append(researchNode('p',
        excluded.map(([reason, count]) => `${count} ${prelockExclusionLabels[reason]}`).join(' · '), 'footnote'));
      list.append(details);
    }
  }
  selection.addEventListener('change', showSeason);
  showSeason();
}

document.getElementById('refreshResearch').addEventListener('click', () => safeAction(refreshResearch));
