import { expect, test } from 'vitest';
import { chartBands, filters } from '../src/lib/filters';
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

test('one week can combine patches, repeated picks and the 2000 boundary', () => {
  const f = filters(new URLSearchParams('from=1970-01-01&to=1970-01-14&interval=week'));
  const blocks = [
    { ...block, day: 0, data: game(2000, 0) },
    { ...block, day: 6, patch: '3', data: game(2001, 1) },
    { ...block, day: 7, patch: 'Unassigned', data: game(2200, 1) },
  ];
  const selection = {
    page: 'civs',
    detail: 'britons',
    f,
    recent: ['1970-01-08', '1970-01-01'],
    eloBands: chartBands,
  };
  const { rows, detailStats } = aggregate(blocks, catalog, selection);
  expect(chartBands).toEqual([1000, 1100, 1200, 1400, 2000]);
  expect(rows.rating).toMatchObject([
    { bucket: 4, picks: 2 },
    { bucket: 5, picks: 4 },
  ]);
  expect(rows.patches).toMatchObject([
    { name: '1970-01-01', picks: 4, rank: 1, rate: 100, share: 50 },
    { name: '1970-01-08', picks: 2, rank: 1, rate: 100, share: 50 },
  ]);
  expect(detailStats).toMatchObject({ picks: 6, total: 12, movement: { change: 0 } });
  const map = aggregate(blocks, catalog, { ...selection, page: 'maps', detail: 'arabia' });
  expect(map.detailStats).toMatchObject({ games: 2, total: 3 });
  expect(map.rows.civs[0].movement).toMatchObject({ previous: '1970-01-01', patch: '1970-01-08' });
  const insights = aggregate(blocks, catalog, { ...selection, page: 'insights', detail: '' });
  expect(insights.trends.filter((row) => row.name === 'britons')).toMatchObject([
    { games: 2, picks: 4 },
    { games: 1, picks: 2 },
  ]);
});

test('map cells count picks by map and Elo, including repeated civs', () => {
  const { mapPicks, matches } = query('', 'maps');
  expect(matches).toBe(3);
  expect(mapPicks).toHaveLength(9);
  expect(mapPicks).toContainEqual({ name: 'britons', map: 'arabia', bucket: 1, picks: 2, wins: 2 });
  expect(query('map=arena', 'maps').mapPicks).toHaveLength(6);
  expect(query('', 'maps', 'arena').mapPicks).toEqual([]);
});

test('team counts deduplicate repeated civs and never pair opposing seats', () => {
  const { teams } = query('mode=team_random_map');
  expect(teams.filter((r) => r.bucket === 0)).toEqual([
    { name: 'britons', partner: 'britons', bucket: 0, size: 2, teams: 1, wins: 1 },
    { name: 'franks', partner: 'franks', bucket: 0, size: 2, teams: 1, wins: 0 },
    { name: 'franks', partner: 'unknown-three', bucket: 0, size: 2, teams: 1, wins: 0 },
    { name: 'unknown-three', partner: 'unknown-three', bucket: 0, size: 2, teams: 1, wins: 0 },
  ]);
  expect(query('mode=co_team_random_map', 'civs', 'britons').teams.every((r) => r.name === r.partner)).toBe(
    true,
  );
  expect(query('').teams).toEqual([]);
});
