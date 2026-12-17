const test = require('node:test');
const assert = require('node:assert/strict');
const { replayEvents, filterReplayEvents, activeReplayEventIndex, replayEventTargets, riverLeaders } = require('../portable_app/web/replay.js');

const lap = (n, start, time, extra = {}) => ({ lap: n, start, end: start + time, time, compound: 'MEDIUM', deleted: false, ...extra });
const session = (race = true) => ({
  race, start: 0, end: 450,
  drivers: [{ number: '1', code: 'NOR' }, { number: '2', code: 'STR' }],
  trackStatus: [{ t: 0, status: '1' }, { t: 150, status: '4' }, { t: 160, status: '4' }, { t: 250, status: '1' }, { t: 300, status: '2' }],
  laps: {
    '1': [lap(1, 0, 100), lap(2, 100, 98, { pitIn: true }), lap(3, 198, 101, { compound: 'HARD' }), lap(4, 299, 96)],
    '2': [lap(1, 1, 102), lap(2, 103, 99)],
  },
});

test('race events come from track status, pit entries, early stops and new fastest laps', () => {
  const events = replayEvents(session());
  assert.deepEqual(events.map(e => [e.t, e.kind, e.label]), [
    [150, 'status', 'Safety car'], [198, 'pit', 'NOR pits'], [202, 'retired', 'STR stops'],
    [202, 'fastest', 'STR fastest lap'], [250, 'green', 'Track clear'], [395, 'fastest', 'NOR fastest lap'],
  ]);
  assert.equal(events.find(e => e.kind === 'pit').detail, 'end of lap 2 · onto hard');
});

test('practice sessions list neutralisations and pits but not retirements or fastest laps', () => {
  const kinds = replayEvents(session(false)).map(e => e.kind);
  assert.deepEqual(kinds, ['status', 'pit', 'green']);
});

test('the track status filter keeps the full VSC sequence and omits driver events', () => {
  const data = session();
  data.trackStatus = [{ t: 150, status: '6' }, { t: 160, status: '7' }, { t: 180, status: '1' }];
  const events = replayEvents(data);
  assert.deepEqual(filterReplayEvents(events, 'status').map(e => e.label), ['Virtual safety car', 'VSC ending', 'Track clear']);
  assert.deepEqual(filterReplayEvents(events, 'pit').map(e => e.label), ['NOR pits']);
  assert.deepEqual(filterReplayEvents(events, 'all'), events);
  assert.deepEqual(filterReplayEvents([], 'fastest'), []);
});

test('event navigation follows the playhead and steps through events sharing a timestamp', () => {
  const events = replayEvents(session());
  assert.deepEqual(replayEventTargets(events, 145), { previous: -1, next: 0 });
  assert.deepEqual(replayEventTargets(events, 400), { previous: 5, next: -1 });

  const jump = { index: 2, t: 197 };
  assert.equal(activeReplayEventIndex(events, 197, jump), 2);
  assert.deepEqual(replayEventTargets(events, 197, jump), { previous: 1, next: 3 });
  assert.equal(activeReplayEventIndex(events, 198, jump), 3);
  assert.deepEqual(replayEventTargets(events, 198, jump), { previous: 1, next: 2 });
});

test('The river keeps the top three at the flag, or the three fastest laps, in colour', () => {
  const race = { 1: [[1, 2], [2, 1]], 4: [[1, 1], [2, 3]], 16: [[1, 3], [2, 2]], 44: [[1, 4]], 55: [] };
  assert.deepEqual(riverLeaders(race, true), ['1', '16', '4']);
  const laps = { 1: [[1, 91.2], [2, 90.4]], 4: [[1, 90.1]], 16: [[1, 92.0]], 44: [[2, 90.9]] };
  assert.deepEqual(riverLeaders(laps, false), ['4', '1', '44']);
});
