import { expect, test } from 'vitest';
import { filters } from '../src/lib/filters';
import { aggregate } from '../src/lib/server/aggregate';

// Two teammates share one civilization. The other team picked two different ones.
function game(elo: number, map: number, mirror = false) {
  const bytes = Buffer.alloc(32);
  bytes.writeInt32BE(elo);
  bytes.writeDoubleBE(650.5, 4);
  bytes.writeUInt16BE(map, 12);
  bytes[14] = Number(mirror);
  bytes[15] = 4;
  bytes.set([0, 0, 1, 1, 0, 0, 1, 1, 0, 1, 2, 0, 0, 2, 2, 0], 16);
  return bytes;
}
const block = {
  patch: '2',
  maps: ['arena', 'arabia'],
  civs: ['one', 'two', 'three'],
  data: Buffer.concat([
    game(937, 0),
    game(1211, 0),
    game(1212, 1),
    game(1567, 0),
    game(1568, 0),
    game(1000, 0, true),
  ]),
};
const catalog = new Map([
  ['one', 'britons'],
  ['two', 'franks'],
]);
function query(params = '', page = 'civs', detail = '') {
  const f = filters(new URLSearchParams('patch=2&min=937&max=1567&cuts=1211&' + params));
  return aggregate([block], catalog, { page, detail, f, recent: ['2', '1'], eloBands: f.cuts });
}

test('exact Elo cutoffs, team pairings, repeated picks, unknown civs and mirrors', () => {
  const { matches, rows, pairs } = query('map=arena');
  expect(matches).toBe(2);
  expect(rows.civs.filter((r) => r.name === 'britons')).toMatchObject([
    { bucket: 0, picks: 2, games: 1, wins: 2, mean: 650.5 },
    { bucket: 1, picks: 2, games: 1, wins: 2, mean: 650.5 },
  ]);
  expect(pairs).toContainEqual({ name: 'britons', opponent: 'unknown-three', pairs: 2, wins: 2, bucket: 0 });
  expect(pairs.some((p) => p.name === 'franks' && p.opponent === 'unknown-three')).toBe(false);
  expect(query('mirrors').matches).toBe(4);
  expect(query('map=absent').matches).toBe(0);
});

test('comparison patches count distinct games even with repeated teammates and multiple blocks', () => {
  const f = filters(new URLSearchParams('patch=3'));
  const { trends, matches } = aggregate([block, block], catalog, {
    page: 'insights',
    detail: '',
    f,
    recent: ['3', '2'],
    eloBands: [],
  });
  expect(matches).toBe(0);
  expect(trends.find((r) => r.name === 'britons')).toMatchObject({ patch: '2', games: 10, picks: 20 });
});

test('map detail retains the full denominator and civ detail retains all opponents', () => {
  expect(query('', 'maps', 'arena').detailStats).toMatchObject({ games: 2, total: 3 });
  const { rows, detailStats } = query('map=arena', 'civs', 'britons');
  expect(detailStats).toMatchObject({ picks: 4, total: 8, mean: 650.5 });
  expect(rows.opponent).toHaveLength(4);
  expect(rows.opponent.every((r) => r.games === 1 && r.wins === 2)).toBe(true);
});

test('detail pages bin game length into 5-minute rows', () => {
  const { rows } = query('', 'civs', 'britons');
  // Each fixture game lasts 650.5 seconds, just under 11 minutes.
  expect(new Set(rows.duration.map((r) => r.name))).toEqual(new Set(['10–15 min']));
  expect(rows.duration.reduce((sum, r) => sum + r.games, 0)).toBe(3);
});
