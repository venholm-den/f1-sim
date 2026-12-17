const assert = require('node:assert/strict');
const test = require('node:test');
const { comparisonRows, comparisonNumber } = require('../portable_app/web/comparison.js');

test('saved run changes sort by magnitude or direction, with unavailable data last', () => {
  const result = { rows: [
    { Driver: 'PIA', win_chance_A: 0.16, win_chance_B: 0.2, win_chance_delta_pp: 4 },
    { Driver: 'NOR', win_chance_A: 0.24, win_chance_B: 0.17, win_chance_delta_pp: -7 },
    { Driver: 'RUS', win_chance_A: 0, win_chance_B: 0, win_chance_delta_pp: 0 },
    { Driver: 'LEC', win_chance_A: null, win_chance_B: 0, win_chance_delta_pp: null },
  ] };
  const order = kind => comparisonRows(result, 'win_chance', kind).map(row => row.driver);
  assert.deepEqual(order('absolute'), ['NOR', 'PIA', 'RUS', 'LEC']);
  assert.deepEqual(order('descending'), ['PIA', 'RUS', 'NOR', 'LEC']);
  assert.deepEqual(order('ascending'), ['NOR', 'RUS', 'PIA', 'LEC']);
  assert.equal(comparisonRows(result, 'win_chance', 'absolute').at(-1).delta, null);
});

test('saved run comparison distinguishes zero, missing values and small signed changes', () => {
  assert.equal(comparisonNumber(0, ' pp', true), '0.00 pp');
  assert.equal(comparisonNumber(null, ' pp', true), '—');
  assert.equal(comparisonNumber(4, ' pp', true), '+4.00 pp');
  assert.equal(comparisonNumber(-0.001, ' pp', true), '>−0.01 pp');
});
