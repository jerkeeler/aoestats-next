import { expect, test } from 'vitest';
import { difference, mapMatrix, opponentMatrix, teamMatrix, type TeamRow } from '../src/lib/matrix';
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
  expect(pair).toEqual({ n: 20, w: 10, rate: 50, thin: false, baseline: 40 });
  expect(difference(pair)).toBe('+10.0 pp');
  expect(cells.get('b/a')).toBe(pair);
  expect(cells.has('a/a')).toBe(false);
  expect(difference(teamMatrix(rows, 2, 0).cells.get('a/b')!)).toBe('—');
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
