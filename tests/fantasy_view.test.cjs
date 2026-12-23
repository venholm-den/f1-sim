const test = require('node:test');
const assert = require('node:assert/strict');
const { transferCriteria, stabilityNote, decisionRows, fantasyAnswers, riskRewardPoints, signedPoints, sprintKeepDefault, transferRiskRows } =
  require('../portable_app/web/fantasy.js');

const team = (points, extra = {}) => ({
  expected_points: points, cost: 99.8, budget_left: 0.2, transfers_in: [], transfers_out: [],
  drivers: [{ code: 'NOR', points: 20.2, boosted: true }, { code: 'GAS', points: 6.5 }], constructors: [], ...extra,
});

test('Fantasy answers describe the best team only', () => {
  const answers = fantasyAnswers({ budget: 100, current: null, teams: [team(118.56, { range: { p10: 53.3, p90: 189.7 } })] });
  assert.deepEqual(answers.map(a => a.value), ['118.6 pts', '53–190', 'NOR 2×', '$99.8m']);
  assert.equal(answers[3].note, '$0.2m left');
  assert.deepEqual(fantasyAnswers({ teams: [] }), []);
});

test('Fantasy answers compare against the held team when one is entered', () => {
  const best = team(110, { transfers_in: ['VER'], transfers_out: ['GAS'] });
  const answers = fantasyAnswers({ budget: 100, current: { expected_points: 104.5 }, teams: [best] });
  assert.deepEqual(answers.map(a => a.label), ['Best team', 'Boost', 'Versus your team']);
  assert.equal(answers[2].value, '+5.5 pts');
  assert.equal(answers[2].note, '1 transfer');
  assert.equal(fantasyAnswers({ budget: 100, current: { expected_points: 104.5 }, teams: [best] }, true)[0].label,
    'Highest projected lineup');
});

test('A boost-only improvement is distinct from keeping the held boost', () => {
  const answers = fantasyAnswers({ current: { expected_points: 95, boost: 'GAS' },
    teams: [team(110, { boost: 'NOR' })] });
  assert.equal(answers.at(-1).note, 'change boost only');
});

test('Keep is the default only for a held lineup on an open Sprint weekend', () => {
  const sprint = { open: true, sprint: true };
  assert.equal(sprintKeepDefault(sprint, {}), true);
  assert.equal(sprintKeepDefault(sprint, null), false);
  assert.equal(sprintKeepDefault({ ...sprint, open: false }, {}), false);
  assert.equal(sprintKeepDefault({ ...sprint, sprint: false }, {}), false);
  assert.equal(sprintKeepDefault(null, {}), false);
});

test('risk and reward uses the spread when every driver has one, else price', () => {
  const drivers = [
    { code: 'NOR', points: 20, floor: 0, ceiling: 40, price: 29 },
    { code: 'GAS', points: 5, floor: 0, ceiling: 10, price: 11 },
    { code: 'ALO', points: 10, floor: 2, ceiling: 27, price: 12 },
  ];
  const chart = riskRewardPoints(drivers, ['GAS']);
  assert.equal(chart.mode, 'spread');
  assert.deepEqual(chart.points.map(p => [p.code, p.x, p.y, p.picked]), [['NOR', 1, 1, false], ['GAS', 0, 0, true], ['ALO', 0.5, 1 / 3, false]]);
  assert.equal(riskRewardPoints(drivers.map(({ floor, ...d }) => d), []).mode, 'price');
  assert.equal(riskRewardPoints(drivers.slice(0, 1), []).mode, 'none');
});

test('stability warnings distinguish independent seeds, old batches and missing checks', () => {
  const check={batches:3, agreement:2, method:'independent_seeds', review:true, matches_primary:false,
    pooled:{assets:['A','B'], boost:'A'}, min_gain:-2, max_gain:1};
  assert.match(stabilityNote(check), /Review.*2\/3 independent seeds.*A, B.*2× A.*−2.0 pts/);
  assert.match(stabilityNote({...check,method:'split_batches'}), /batches from one run/);
  assert.match(stabilityNote(null), /No verified/);
});

test('signed points use a real minus sign', () => {
  assert.equal(signedPoints(-0.25), '−0.3 pts');
  assert.equal(signedPoints(0), '0.0 pts');
});

test('transfer rows show net gain and paired chance for the primary forecast', () => {
  const keep = { boost: 'AAA', projected: { FP1: 100, SQ: 120 } };
  const move = { boost: 'BBB', projected: { FP1: 103, SQ: 128 }, gain: { FP1: 3, SQ: 8 },
    transfers_in: ['BBB'], transfers_out: ['CCC'], transfer_penalty: -10 };
  const lineups = { Keep: keep, 'Free transfers': { ...keep, transfers_in: [], gain: { SQ: 0 } },
    'Paid transfers allowed': move };
  const rows = decisionRows(lineups, ['FP1', 'SQ'], 'SQ',
    { win_chances: { 'Free transfers': 0, 'Paid transfers allowed': .637 } });
  assert.equal(rows[0]['Chance to beat Keep'], '—');
  assert.equal(rows[1]['Chance to beat Keep'], '0%');
  assert.equal(rows[2]['Chance to beat Keep'], '63.7%');
  assert.equal(rows[2]['Expected gain vs Keep'], '+8.0 pts');
  assert.equal(rows[2]['SQ · primary net pts'], '128.0');
  assert.equal(decisionRows(lineups, ['SQ'], 'SQ', null)[2]['Chance to beat Keep'], 'Unavailable');
  assert.ok(!('Chance to beat Keep' in decisionRows({ 'Best draft': { ...keep, assets: ['AAA'] } },
    ['SQ'], 'SQ', null)[0]));
});

test('paired transfer risk distinguishes a tie from missing evidence', () => {
  const lineups = { Keep: {}, 'Free transfers': {}, 'Paid transfers allowed': {} };
  const outcome = { loss: 0, tie: 1, win: 0, p10: 0, p90: 0 };
  assert.deepEqual(transferRiskRows(lineups, null), []);
  assert.deepEqual(transferRiskRows(lineups, { win_chances: { 'Free transfers': 0 } }), []);
  const rows = transferRiskRows(lineups, { outcomes: { 'Free transfers': outcome,
    'Paid transfers allowed': { loss: .5, tie: .25, win: .25, p10: -3.5, p90: 7 } } });
  assert.deepEqual(rows.map(row => row.name), ['Free transfers', 'Paid transfers allowed']);
  assert.deepEqual(rows[0].segments.map(segment => segment.percentage), ['0%', '100%', '0%']);
  assert.deepEqual(rows[1].segments.map(segment => segment.percentage), ['50%', '25%', '25%']);
  assert.equal(rows[1].range, '−3.5 pts to +7.0 pts');
});

test('transfer criteria score fixed moves separately from optimiser agreement', () => {
  const data={primary_stage:'FP3', lineups:{Free:{gain:{FP3:10}}},
    keep_comparison:{outcomes:{Free:{win:.57}}},
    stability:{method:'independent_seeds',batches:3,move_gains:{Free:[1,2,0]}}};
  const limits={gainFloor:10,winFloor:57,requireSeeds:true};
  const status=(override={})=>transferCriteria(data,'Free',{...limits,...override}).status;
  assert.match(status(), /zero/);
  assert.equal(status({requireSeeds:false}),'Meets criteria');
  data.stability.move_gains.Free[2]=3;
  assert.equal(status(),'Meets criteria');
  assert.match(status({gainFloor:10.01}),/Insufficient/);
  assert.match(status({winFloor:58}),/Below/);
  assert.match(status({winFloor:NaN}),/Check/);
  data.stability.method='split_batches';
  assert.match(status(),/Missing/);
  data.lineups.Free.gain.FP3=0;
  assert.match(status({gainFloor:0,winFloor:0,requireSeeds:false}),/Insufficient/);
});

test('Fantasy panes fall back to the weekly decision', () => {
  const { fantasyPaneFor } = require('../portable_app/web/fantasy.js');
  assert.equal(fantasyPaneFor('chips'), 'chips');
  assert.equal(fantasyPaneFor('data'), 'data');
  assert.equal(fantasyPaneFor(null), 'week');
  assert.equal(fantasyPaneFor('research'), 'week');
});

test('Lineup tiles add, remove and respect the five and two limits', () => {
  const { toggleLineup } = require('../portable_app/web/fantasy.js');
  const kinds = { NOR:'driver', PIA:'driver', VER:'driver', LEC:'driver', HAM:'driver', ALB:'driver', MCL:'constructor', MER:'constructor', FER:'constructor' };
  assert.deepEqual(toggleLineup(['NOR'], 'PIA', 'driver', kinds).codes, ['NOR', 'PIA']);
  assert.deepEqual(toggleLineup(['NOR', 'PIA'], 'NOR', 'driver', kinds).codes, ['PIA']);
  const full = toggleLineup(['NOR','PIA','VER','LEC','HAM'], 'ALB', 'driver', kinds);
  assert.deepEqual(full.codes, ['NOR','PIA','VER','LEC','HAM']);
  assert.match(full.message, /Remove a driver first/);
  assert.match(toggleLineup(['MCL','MER'], 'FER', 'constructor', kinds).message, /holds 2/);
});

test('Team columns lead with the suggested move against Keep', () => {
  const { teamColumnView } = require('../portable_app/web/fantasy.js');
  const empty = teamColumnView({ slot: 'T2', saved_at: null, options: [] });
  assert.equal(empty.saved, false);
  assert.equal(empty.headline, 'No team saved for this weekend');
  const keep = { name: 'Keep', assets: [], boost: 'NOR', transfers_in: [], transfers_out: [], projected: 100, gain: 0 };
  const swap = { name: 'Paid transfers allowed', assets: [], boost: 'VER', transfers_in: ['VER'], transfers_out: ['GAS'],
    projected: 108, gain: 8, win: 0.64, p10: -6, p90: 21 };
  const view = teamColumnView({ slot: 'T1', name: 'Main', saved_at: '2026-11-28T10:00:00Z', held: ['NOR'],
    held_boost: 'NOR', bank: 0.4, free_transfers: 2, primary_stage: 'FP3', suggested: swap.name, options: [keep, swap] });
  assert.equal(view.title, 'T1 · Main');
  assert.equal(view.headline, 'Out GAS / In VER');
  assert.equal(view.gain, 8);
  assert.deepEqual(view.range, [-6, 21]);
  assert.deepEqual(view.rows.map(row => row.suggested), [false, true]);
  const stay = teamColumnView({ slot: 'T1', saved_at: 'x', held: [], options: [keep, swap], suggested: 'Keep' });
  assert.equal(stay.headline, 'Keep');
  assert.equal(stay.gain, null);
  assert.equal(stay.note, undefined);
  const sprint = teamColumnView({ slot: 'T3', saved_at: 'x', held: [], options: [keep, swap], suggested: 'Keep',
    sprint_keep: true });
  assert.equal(sprint.headline, 'Keep');
  assert.match(sprint.note, /Sprint weekend/);
});

test('Chip grid puts each planned chip under its round and values the bank', () => {
  const { chipCalendarGrid, cashValue } = require('../portable_app/web/fantasy.js');
  const grid = chipCalendarGrid([
    { round: 5, event: 'A', sprint: true, chip: 'no_negative', gain: 12 },
    { round: 6, event: 'B', chip: null, gain: null },
    { round: 7, event: 'C', chip: 'final_fix', gain: 4 },
    { round: 8, event: 'D', chip: 'autopilot', gain: null },
  ]);
  assert.deepEqual(grid.rounds.map(r => r.round), [5, 6, 7, 8]);
  assert.deepEqual(grid.rows.map(r => r.chip), ['no_negative', 'autopilot', 'final_fix']);
  assert.deepEqual(grid.rows[0].cells, [{ kind: 'play', gain: 12 }, null, null, null]);
  assert.deepEqual(grid.rows[1].cells[3], { kind: 'reassess' });
  assert.deepEqual(grid.rows[2].cells[2], { kind: 'review' });
  assert.deepEqual(chipCalendarGrid(null), { rounds: [], rows: [] });
  assert.deepEqual(cashValue(10), { races: 10, points: 17 });
});

test('Board rows show range, estimated price change and holders', () => {
  const { boardRows, teamColumnView } = require('../portable_app/web/fantasy.js');
  const rows = boardRows({ rows: [
    { code: 'NOR', asset_type: 'driver', price: 30.4, points: 24.26, value: 0.8, range: [3, 48.5], next_price: 30.7,
      price_change: 0.3, held_by: ['T1', 'T3'] },
    { code: 'MCL', asset_type: 'constructor', price: 32, points: null, value: null, range: null, next_price: 32,
      price_change: null, held_by: [] },
  ] });
  assert.deepEqual(rows[0], { Asset: 'NOR', Type: 'Driver', Price: '30.4', 'Expected points': '24.3', 'Pts per $m': '0.80',
    'Low points (P10)': '3.0', 'High points (P90)': '48.5', 'Next price': '30.7', Change: '+$0.3m', 'Held by': 'T1 T3' });
  assert.equal(rows[1].Change, '$0.0m');
  assert.equal(rows[1]['Expected points'], null);
  const tool = teamColumnView({ slot: 'T3', saved_at: null, options: [] });
  assert.equal(tool.title, 'T3 · Tool team');
  assert.match(tool.note, /frozen pick/);
});
