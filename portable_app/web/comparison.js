const comparisonMetrics = {
  win_chance: { label: 'Win chance', probability: true },
  podium_chance: { label: 'Podium chance', probability: true },
  avg_finish: { label: 'Expected finish', note: 'A lower finish position is better.' },
  avg_fantasy_points: { label: 'Expected Fantasy points', unit: ' pts' },
};

function comparisonValue(value) {
  if (typeof value !== 'number' && (typeof value !== 'string' || !value.trim())) return null;
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

function comparisonRows(payload, key, order) {
  const deltaKey = `${key}_delta${comparisonMetrics[key].probability ? '_pp' : ''}`;
  const rows = payload.rows.map(row => {
    const first = comparisonValue(row[`${key}_A`]);
    const second = comparisonValue(row[`${key}_B`]);
    return { driver: String(row.Driver), first, second,
      delta: first === null || second === null ? null : comparisonValue(row[deltaKey]) };
  });
  const sortValue = delta => order === 'ascending' ? delta : order === 'descending' ? -delta : -Math.abs(delta);
  return rows.sort((a, b) => {
    const left = a.delta === null ? Infinity : sortValue(a.delta);
    const right = b.delta === null ? Infinity : sortValue(b.delta);
    return left - right || a.driver.localeCompare(b.driver);
  });
}

function comparisonNumber(value, unit = '', signed = false) {
  if (value === null) return '—';
  const magnitude = Math.abs(value);
  const rounded = magnitude.toFixed(2);
  if (rounded === '0.00' && magnitude !== 0) {
    if (signed) return value > 0 ? `<+0.01${unit}` : `>−0.01${unit}`;
    return `<0.01${unit}`;
  }
  const sign = rounded === '0.00' ? '' : value < 0 ? '−' : signed ? '+' : '';
  return `${sign}${rounded}${unit}`;
}

function renderComparison(payload) {
  const metricKey = $('comparisonMetric').value;
  const metric = comparisonMetrics[metricKey];
  const rows = comparisonRows(payload, metricKey, $('comparisonOrder').value);
  const largest = Math.max(0, ...rows.map(row => Math.abs(row.delta ?? 0)));
  const valueText = value => comparisonNumber(value === null || !metric.probability ? value : value * 100,
    metric.probability ? '%' : metric.unit);
  const deltaText = value => comparisonNumber(value, metric.probability ? ' pp' : metric.unit, true);
  $('comparisonNote').textContent = [
    'Change is Run B minus Run A.',
    metric.probability ? 'pp = percentage points.' : metric.note,
    rows.some(row => row.delta === null) ? '— indicates a missing value.' : null,
  ].filter(Boolean).join(' ');
  $('comparisonTable').innerHTML = `<table aria-label="${metric.label} by driver"><thead><tr>
    <th scope="col">Driver</th><th scope="col" class="num">Run A</th><th scope="col" class="num">Run B</th>
    <th scope="col" class="num">Change</th><th scope="col" class="comparison-bar-cell">Change magnitude</th>
    </tr></thead><tbody>${rows.map(row => {
    const fill = largest > 0 && row.delta !== null ? 50 * Math.abs(row.delta) / largest : 0;
    const direction = row.delta < 0 ? 'negative' : 'positive';
    return `<tr><th scope="row">${escapeHtml(row.driver)}</th><td class="num">${escapeHtml(valueText(row.first))}</td>
      <td class="num">${escapeHtml(valueText(row.second))}</td><td class="num">${escapeHtml(deltaText(row.delta))}</td>
      <td class="comparison-bar-cell"><div class="comparison-bar" aria-hidden="true">${fill ?
        `<span class="${direction}" style="width:${fill}%"></span>` : ''}</div></td></tr>`;
  }).join('')}</tbody></table>`;
}

if (typeof module !== 'undefined' && module.exports) module.exports = { comparisonRows, comparisonNumber };
