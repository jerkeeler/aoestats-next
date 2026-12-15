import { expect, test } from 'vitest';
import { byWinRate, civProfile, rankRows, mapQuery, clock } from '../src/lib/ranked';
import { patchLabel } from '../src/lib/navigation';
import { patchHistory } from '../src/lib/history';
import type { Row } from '../src/lib/server/stats';

const releases = ['2', '1'];
const all = [
  { name: 'a', patch: '1', bucket: 0, games: 8, picks: 8, wins: 2 },
  { name: 'b', patch: '1', bucket: 0, games: 2, picks: 2, wins: 1 },
  { name: 'a', patch: '2', bucket: 0, games: 3, picks: 3, wins: 3 },
  { name: 'b', patch: '2', bucket: 0, games: 2, picks: 2, wins: 0 },
  { name: 'a', patch: '2', bucket: 1, games: 7, picks: 7, wins: 3 },
  { name: 'b', patch: '2', bucket: 1, games: 8, picks: 8, wins: 4 },
];
const calendar = [...releases].reverse().map((number) => ({ number, released: null }));
test('uses combined wins and picks for matrix order, with alphabetical ties', () => {
  const rows = [
    { name: 'c', bucket: 0, games: 1, picks: 1, wins: 1 },
    { name: 'a', bucket: 0, games: 4, picks: 4, wins: 2 },
    { name: 'b', bucket: 0, games: 2, picks: 2, wins: 1 },
    { name: 'c', bucket: 1, games: 9, picks: 9, wins: 2 },
  ];
  expect(byWinRate(rows).map((r) => r.name)).toEqual(['a', 'b', 'c']);
  expect(byWinRate(rows, 0).map((r) => r.name)).toEqual(['c', 'a', 'b']);
});
test('patch labels handle missing descriptions and keep the patch number', () => {
  expect(patchLabel('169123', 'Naval overhaul')).toBe('169123 · Naval overhaul');
  expect(patchLabel('169123', '  ')).toBe('169123');
  expect(patchLabel(169123)).toBe('169123');
});
test('limiting chart history preserves all-patch metrics', () => {
  const profile = civProfile(all, 'a', 'all', ['2'], 1, false)!;
  expect(profile.patches.map((p) => p.name)).toEqual(['2']);
  expect(profile.detailStats).toMatchObject({ picks: 18, wins: 8 });
});
test('rank, share and rank change use all picks before filtering to the detail', () => {
  const profile = civProfile(all, 'a', '2', releases, 1500, true)!;
  expect(profile.detailStats).toMatchObject({
    rank: 1,
    picks: 10,
    total: 20,
    share: 50,
    mean: 1500,
    movement: { change: 1 },
  });
  expect(profile.rating.map((r) => r.share)).toEqual([60, (100 * 7) / 15]);
  expect(profile.rating.map((r) => r.population)).toEqual([5, 15]);
  const [old, current] = patchHistory(calendar, profile.patches, -1).points;
  expect(old).toMatchObject({ rank: 2, picks: 8, share: 80, rate: 25 });
  expect(current).toMatchObject({ rank: 1, picks: 10, share: 50, rate: 60 });
  expect(patchHistory(calendar, profile.patches, 1).points[1]).toMatchObject({
    rank: 2,
    picks: 7,
    share: (100 * 7) / 15,
  });
});
test('combined rankings are weighted, gaps are distinct from zero pick share', () => {
  const profile = civProfile(
    [...all, { name: 'a', patch: 'Unassigned', bucket: 0, games: 2, picks: 2, wins: 1 }],
    'b',
    'all',
    releases,
    1,
    true,
  )!;
  const { points, unassigned } = patchHistory(calendar, profile.patches, -1);
  expect(unassigned).toBe(0);
  expect(points.map((p) => p.share)).toEqual([20, 50]);
  expect(points.map((p) => p.rank)).toEqual([1, 2]);
  expect(profile.detailStats.share).toEqual(37.5);
  const onlyA = civProfile(all.slice(0, 3), 'b', 'all', releases, 1, true)!;
  expect(patchHistory(calendar, onlyA.patches, -1).points[1]).toMatchObject({
    rank: null,
    picks: 0,
    share: 0,
  });
});
test('stable ranks within each Elo band, missing comparisons and map filtering', () => {
  const rows: Row[] = all
    .filter((r) => r.patch === '2')
    .map((r) => ({ ...r, games: r.picks, rate: (r.wins / r.picks) * 100, share: 0 }));
  rankRows(rows, all, releases);
  expect(rows.map((r) => r.rank)).toEqual([1, 2, 2, 1]);
  expect(rows.map((r) => r.movement?.change)).toEqual([1, -1, null, null]);
  expect(clock(3599.9)).toEqual('60:00');
  expect(mapQuery('?map=arabia&min=1050&patch=all')).toBe('?min=1050&patch=all');
});
