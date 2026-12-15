import { expect, test } from 'vitest';
import { patchHistory } from '../src/lib/history';
const calendar = ['40', '9', '22'].map((number) => ({ number, released: null }));
const rows = [
  { name: '40', bucket: 0, picks: 2, wins: 0 },
  { name: '40', bucket: 1, picks: 8, wins: 7 },
  { name: '22', bucket: 0, picks: 4, wins: 4 },
  { name: 'Unassigned', bucket: 0, picks: 1, wins: 1 },
];
test('preserves release order and gaps, weighting by picks across bands', () => {
  const { points, unassigned } = patchHistory(calendar, rows, -1);
  expect(points.map((p) => p.rate)).toEqual([70, null, 100]);
  expect(unassigned).toBe(1);
});
test('keeps zero wins distinct from an empty band', () => {
  expect(patchHistory(calendar, rows, 0).points.map((p) => p.rate)).toEqual([0, null, 100]);
  expect(patchHistory(calendar, rows, 1).unassigned).toBe(0);
  expect(patchHistory(calendar, rows, 2).points.every((p) => p.rate === null)).toBe(true);
});
