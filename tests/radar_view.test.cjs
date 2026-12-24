const test = require('node:test');
const assert = require('node:assert/strict');
global.finite = value => value !== null && value !== '' && Number.isFinite(Number(value));
const { radarFit, radarAt, radarPct, radarSessionIcon } = require('../portable_app/web/radar.js');

const square = [{ x: 0, y: 0 }, { x: 100, y: 0 }, { x: 100, y: 50 }, { x: 0, y: 50 }];

test('track outline fits inside the box it is given', () => {
  const box = { x: 10, y: 20, w: 300, h: 200 };
  const fit = radarFit(square, box, 1);
  for (const [x, y] of fit.points) {
    assert.ok(x >= box.x - 0.5 && x <= box.x + box.w + 0.5, `x ${x}`);
    assert.ok(y >= box.y - 0.5 && y <= box.y + box.h + 0.5, `y ${y}`);
  }
});

test('lap fraction walks the outline from the start line', () => {
  const fit = radarFit(square, { x: 0, y: 0, w: 300, h: 300 }, 1);
  const start = radarAt(fit.points, 0), half = radarAt(fit.points, 0.5);
  assert.deepEqual(start.map(Math.round), fit.points[0].map(Math.round));
  assert.ok(Math.hypot(half[0] - start[0], half[1] - start[1]) > 50);
});

test('percentages and session icons', () => {
  assert.equal(radarPct(0.243), '24%');
  assert.equal(radarPct(0.001), '<1%');
  assert.equal(radarPct(null), '—');
  assert.match(radarSessionIcon(12, 'wet'), /rd-rain/);
});
