import { expect, test } from 'vitest';
import { placeCrests, frame, quadrant, trails, chartScale, comparisonWindow } from '../src/lib/insightSeries';

const sample = [
  { name: 'a', games: 30, picks: 30, wins: 15, bucket: 0 },
  { name: 'a', games: 10, picks: 10, wins: 10, bucket: 1 },
  { name: 'b', games: 20, picks: 20, wins: 11, bucket: 0 },
  { name: 'c', games: 10, picks: 10, wins: 4, bucket: 1 },
  { name: 'd', games: 30, picks: 30, wins: 10, bucket: 1 },
];

test('rolls up wins and picks before computing the classification', () => {
  const current = frame('1', sample, -1);
  expect(current.points[0]).toEqual({ name: 'a', games: 40, picks: 40, wins: 25, rate: 62.5, share: 40 });
  expect(current.meanShare).toBe(25);
  expect(current.meanWin).toBe(50);
  expect(current.points.map((p) => quadrant(p, current))).toEqual([
    'Meta',
    'Hidden gems',
    'Meh',
    'Fan favorites',
  ]);
});
test('include 50 games across bands and hide 49 games even with more picks', () => {
  const rows = [
    { name: 'a', bucket: 0, games: 30, picks: 30, wins: 12 },
    { name: 'a', bucket: 1, games: 20, picks: 20, wins: 13 },
    { name: 'rare', bucket: 0, games: 49, picks: 75, wins: 75 },
  ];
  const current = frame('1', rows, -1, 50);
  expect(current.hidden).toBe(1);
  expect(current.points).toMatchObject([{ name: 'a', games: 50, share: 40, rate: 50 }]);
  expect(current.meanShare).toBe(40);
  expect(chartScale([current]).rates.at(-1)).toBeLessThan(100);
  const empty = frame('2', rows, 0, 50);
  expect(empty.points).toEqual([]);
  expect(trails([current, empty, current], 2)).toEqual([]);
});

test('Elo bands use the matching denominator only and preserve zero-win records', () => {
  const current = frame('1', sample, 0);
  expect(current.points).toHaveLength(2);
  expect(current.points[0].share).toBe(60);
  expect(current.meanWin).toBeCloseTo(52.5);
  expect(frame('1', [{ ...sample[0], wins: 0 }], 0).points[0].rate).toBe(0);
  expect(frame('1', sample, 2).points).toEqual([]);
});
test('animate up to the chosen patch and never connect through missing observations', () => {
  const patches = ['8', '7', '6', '5', '4', '3', '2', '1'];
  expect(comparisonWindow(patches, 'all')).toEqual(patches.slice(0, 5));
  expect(comparisonWindow(patches, '7')).toEqual(['7', '6', '5', '4', '3']);
  expect(comparisonWindow(patches, '3')).toEqual(['3', '2', '1']);
  expect(comparisonWindow(patches, '9')).toEqual([]);
  const frames = [frame('1', sample, -1), frame('2', [], 0), frame('3', sample, 0), frame('4', sample, -1)];
  expect(trails(frames, 2)).toHaveLength(0);
  expect(trails(frames, 3).map((t) => t.from.name)).toEqual(['a', 'b']);
});
test('keeps crests in view even with no samples, one civilization or extreme values', () => {
  for (const rows of [
    [],
    [sample[0]],
    sample,
    [
      { ...sample[0], wins: 0 },
      { ...sample[2], wins: 20 },
    ],
  ]) {
    const current = frame('1', rows, -1);
    const { x, y } = chartScale([current]);
    for (const point of current.points) {
      expect(x(point.share)).toBeGreaterThan(0);
      expect(x(point.share)).toBeLessThan(100);
      expect(y(point.rate)).toBeGreaterThan(0);
      expect(y(point.rate)).toBeLessThan(100);
    }
  }
});

test('spreads overlapping crests without changing measurements or quadrant', () => {
  const current = frame(
    '1',
    [
      { name: 'first', games: 30, picks: 30, wins: 16, bucket: 0 },
      { name: 'second', games: 30, picks: 30, wins: 16, bucket: 0 },
      { name: 'third', games: 40, picks: 40, wins: 18, bucket: 0 },
    ],
    -1,
  );
  const scale = chartScale([current]);
  const [a, b] = placeCrests(current, scale, 300, 320);
  expect([a.x, a.y]).toEqual([b.x, b.y]);
  expect([a.cx, a.cy]).not.toEqual([b.cx, b.cy]);
  expect(b.cx).toBeLessThan(scale.x(current.meanShare));
  expect(b.cy).toBeLessThan(scale.y(current.meanWin));
  expect(placeCrests(current, scale, 0, 0).every((p) => p.x === p.cx && p.y === p.cy)).toBe(true);
});
