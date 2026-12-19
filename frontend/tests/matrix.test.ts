import { expect, test } from 'vitest';
import {
  difference,
  mapMatrix,
  opponentMatrix,
  synergyDirection,
  teamMatrix,
  type TeamRow,
} from '../src/lib/matrix';
import { TeamCounts } from '../src/lib/server/teams';

test('map rates use all selected picks on that map, and each civ’s own weighted baseline', () => {
  const rows = [
    { name: 'a', map: 'arena', bucket: 0, picks: 20, wins: 12 },
    { name: 'a', map: 'arena', bucket: 1, picks: 10, wins: 0 },
    { name: 'b', map: 'arena', bucket: 1, picks: 30, wins: 18 },
    { name: 'a', map: 'arabia', bucket: 0, picks: 10, wins: 8 },
  ];
  const { cells, names } = mapMatrix(rows, -1);
  expect(names).toEqual(['b', 'a']);
  expect(difference(cells.get('a/arena')!)).toBe('-10.0 pp');
  expect(cells.get('a/arena')).toEqual({ n: 30, w: 12, rate: 40, baseline: 50, share: 50, thin: false });
  expect(mapMatrix(rows, 0).cells.get('a/arena')).toMatchObject({ rate: 60, share: 100 });
  expect(opponentMatrix([{ name: 'a', opponent: 'b', pairs: 5, wins: 3, bucket: 1 }], 1).get('a/b')).toEqual({
    n: 5,
    w: 3,
    rate: 60,
    thin: true,
  });
});

test('synergy compares the pair with both civs apart after combining bands', () => {
  const rows: TeamRow[] = [
    { name: 'a', partner: 'a', size: 2, bucket: 0, teams: 20, wins: 10 },
    { name: 'b', partner: 'b', size: 2, bucket: 0, teams: 20, wins: 10 },
    { name: 'a', partner: 'b', size: 2, bucket: 0, teams: 20, wins: 10 },
    { name: 'a', partner: 'a', size: 2, bucket: 1, teams: 40, wins: 12 },
    { name: 'b', partner: 'b', size: 2, bucket: 1, teams: 20, wins: 10 },
    { name: 'a', partner: 'a', size: 3, bucket: 0, teams: 20, wins: 20 },
  ];
  const { cells } = teamMatrix(rows, 2, -1);
  const pair = cells.get('a/b')!;
  expect(pair).toMatchObject({ n: 20, w: 10, rate: 50, thin: false, baseline: 30 });
  expect(pair.margin).toBeCloseTo(196 * Math.sqrt(0.25 / 20 + 0.21 / 40 + 0.25 / 20));
  expect(difference(pair)).toBe('+20.0 ±34.1 pp');
  expect(synergyDirection(pair)).toBe(0);
  expect(cells.get('b/a')).toBe(pair);
  expect(cells.has('a/a')).toBe(false);
  const missing = teamMatrix(rows, 2, 0).cells.get('a/b')!;
  expect(missing.margin).toBeUndefined();
  expect(difference(missing)).toBe('—');
  expect(synergyDirection(missing)).toBe(0);
});

test('synergy order counts positive minus negative partners and breaks ties by team win rate then name', () => {
  const rows: TeamRow[] = [
    ...Object.entries({ f: 500, a: 500, b: 450, c: 550, d: 500, e: 500 }).map(([name, wins]) => ({
      name,
      partner: name,
      size: 2,
      bucket: 0,
      teams: 1000,
      wins,
    })),
    { name: 'a', partner: 'b', size: 2, bucket: 0, teams: 100, wins: 70 },
    { name: 'a', partner: 'd', size: 2, bucket: 0, teams: 100, wins: 70 },
    { name: 'c', partner: 'd', size: 2, bucket: 0, teams: 100, wins: 30 },
    { name: 'c', partner: 'e', size: 2, bucket: 0, teams: 100, wins: 30 },
    { name: 'e', partner: 'f', size: 2, bucket: 0, teams: 100, wins: 52 },
    { name: 'c', partner: 'f', size: 2, bucket: 0, teams: 10, wins: 10 },
  ];
  const { cells, names } = teamMatrix(rows, 2, -1, 'synergy');
  expect(synergyDirection(cells.get('e/f')!)).toBe(0);
  expect(synergyDirection(cells.get('c/f')!)).toBe(1);
  expect(names).toEqual(['a', 'b', 'd', 'f', 'e', 'c']);
  const byRate = teamMatrix(rows, 2, -1);
  expect(byRate.names).toEqual(['c', 'a', 'd', 'e', 'f', 'b']);
  expect(byRate.cells).toEqual(cells);
});

test.each([
  [53, 52, 55, 55, 0],
  [53, 52, 80, 55, 1],
  [53, 52, 30, 55, -1],
  [90, 80, 70, 100, -1],
  [15, 25, 30, 0, 1],
])('uses both advantages apart (%i, %i) to evaluate %i wins together', (a, b, wins, expected, direction) => {
  const rows = [
    { name: 'a', partner: 'a', size: 4, bucket: 0, teams: 200, wins: a + wins },
    { name: 'b', partner: 'b', size: 4, bucket: 0, teams: 200, wins: b + wins },
    { name: 'a', partner: 'b', size: 4, bucket: 0, teams: 100, wins },
  ];
  const pair = teamMatrix(rows, 4, 0).cells.get('a/b')!;
  expect(pair.baseline).toBe(expected);
  expect(synergyDirection(pair)).toBe(direction);
});

test('keeps uncertainty for one win together and unanimous results apart', () => {
  const rows = [
    { name: 'a', partner: 'a', size: 3, bucket: 0, teams: 2, wins: 2 },
    { name: 'b', partner: 'b', size: 3, bucket: 0, teams: 2, wins: 1 },
    { name: 'a', partner: 'b', size: 3, bucket: 0, teams: 1, wins: 1 },
  ];
  const pair = teamMatrix(rows, 3, 0).cells.get('a/b')!;
  expect(pair.thin).toBe(true);
  expect(pair.margin).toBeCloseTo((Math.sqrt(3) * 100 * 1.96 ** 2) / (1 + 1.96 ** 2));
  expect(synergyDirection(pair)).toBe(0);
  expect(synergyDirection({ ...pair, margin: 50 })).toBe(0);
});

test.each([3, 4])('Teams of %i count distinct pairs on both sides regardless of seat order', (size) => {
  const counts = new TeamCounts(['a', 'b', 'c', 'd'], 1, null);
  const data = Buffer.alloc(size * 8);
  for (let i = 0; i < size; i++) {
    data.set([0, i, 1, 1, 0, size - i - 1, 2, 0], 8 * i);
  }
  counts.addGame(new DataView(data.buffer, data.byteOffset, data.length), 0, 2 * size, [0, 1, 2, 3], 0);
  const rows = counts.rows();
  expect(rows).toHaveLength((size * (size + 1)) / 2);
  expect(rows.every((r) => r.teams === 2 && r.wins === 1 && r.size === size)).toBe(true);
});
