import { expect, test, vi } from 'vitest';
import pg from 'pg';
import {
  comparisons,
  curves,
  gapInterval,
  masteryScale,
  sortedComparisons,
  winScale,
} from '../src/lib/mastery';
import { filters } from '../src/lib/filters';
import { masteryReport } from '../src/lib/server/mastery';
import { defaultRange, recentDates } from '../src/lib/time';

vi.mock('$app/env/private', () => ({ REDIS_URL: '' }));

const rows = [
  { name: 'britons', band: 1, games: 400, wins: 220, players: 50, margin: 5 },
  { name: 'britons', band: 3, games: 199, wins: 90, players: 100, margin: 3 },
  { name: 'britons', band: 0, games: 200, wins: 90, players: 200, margin: 6 },
  { name: 'britons', band: 2, games: 201, wins: 100, players: 49, margin: 4 },
  { name: 'franks', band: 0, games: 500, wins: 499, players: 500, margin: 1 },
].map((row) => ({
  ...row,
  gap_margin: row.band === 1 ? 12 : null,
  classified: 400,
  classified_players: 50,
  specialists: 100,
}));

test('experience thresholds suppress sparse points without dropping their picks from totals', () => {
  const result = curves(rows);
  expect(result[0].points).toEqual([
    expect.objectContaining({ label: '0', rate: 45, low: 39, high: 51 }),
    expect.objectContaining({ label: '1–20', rate: 55 }),
    null,
    null,
  ]);
  expect(result[1].points[0]?.high).toBe(100);
  expect(result[0].overall).toBe(50);
  expect(comparisons(result)).toEqual([
    {
      name: 'britons',
      first: 45,
      returning: 55,
      regular: null,
      veteran: null,
      returningGap: 10,
      regularGap: null,
      regularMargin: null,
      returningMargin: 12,
      coverage: 40,
      specialistShare: 25,
      share: 40,
      games: 400,
      players: 50,
    },
  ]);
  expect(comparisons(curves([]))).toEqual([]);
});

test('report observed sample sizes even when a rate is sparse or absent', () => {
  const [britons, franks] = curves(rows);
  expect(britons.samples[2]).toEqual({ games: 201, players: 49 });
  expect(franks.samples[3]).toEqual({ games: 0, players: 0 });
  for (const counts of [{ classified: 199 }, { classified_players: 49 }]) {
    expect(curves(rows.map((row) => ({ ...row, ...counts })))[0].specialistShare).toBeNull();
  }
  expect(curves(rows.map((row) => ({ ...row, specialists: 0 })))[0].specialistShare).toBe(0);
});

test('gap colors require the entire interval to lie on one side of zero', () => {
  expect(gapInterval(2, null)).toBeNull();
  expect(gapInterval(-2, 2)).toEqual({ low: -4, high: 0, positive: false, negative: false });
  expect(gapInterval(1, 2)).toEqual({ low: -1, high: 3, positive: false, negative: false });
  expect(gapInterval(3, 2)?.positive).toBe(true);
  expect(gapInterval(-3, 2)?.negative).toBe(true);
});

test('later rates qualify independently and missing rates sort last in both directions', () => {
  const [top] = comparisons(curves(rows.map((row) => ({ ...row, games: 400, players: 50 }))));
  expect(top.regular).toBe(25);
  expect(top.regularGap).toBe(2.5);
  expect(top.veteran).toBe(22.5);
  const [sparse] = comparisons(curves(rows));
  const data = [
    { ...sparse, name: 'aztecs' },
    top,
    { ...top, name: 'franks', regular: 24, regularGap: 1.5, veteran: 23 },
  ];
  for (const key of ['regular', 'regularGap', 'veteran'] as const) {
    const sorted = (ascending: boolean) => sortedComparisons(data, key, ascending).map((r) => r.name);
    const names = key === 'veteran' ? ['britons', 'franks'] : ['franks', 'britons'];
    expect(sorted(true)).toEqual([...names, 'aztecs']);
    expect(sorted(false)).toEqual([...names.reverse(), 'aztecs']);
  }
});

test('the Insights scale includes 21–50 trails and ignores 50+ rates', () => {
  const [row] = comparisons(curves(rows));
  expect(masteryScale([{ ...row, veteran: 80 }]).ticks).toEqual(winScale([45, 55]).ticks);
  expect(masteryScale([{ ...row, regular: 39, veteran: 80 }]).ticks).toEqual(winScale([45, 55, 39]).ticks);
});

test('sort before taking the top ten, break ties by name and keep the chart centered', () => {
  const [top] = comparisons(curves(rows));
  const data = [{ ...top, name: 'mongols' }, top, { ...top, name: 'aztecs', returningGap: -1 }];
  expect(sortedComparisons(data, 'returningGap', false).map((r) => r.name)).toEqual([
    'britons',
    'mongols',
    'aztecs',
  ]);
  expect(sortedComparisons(data, 'returningGap', true)[0].returningGap).toBe(-1);
  expect(sortedComparisons(data, 'name', true)[0].name).toBe('aztecs');
  expect(data[0].name).toBe('mongols');
  const scale = winScale([45, 55]);
  expect(scale.ticks).toEqual([44, 47, 50, 53, 56]);
  expect(scale.position(50)).toBe(50);
  expect(scale.position(56)).toBe(90);
});

test('default dates read the stored report and other dates use the exact query', async () => {
  const report = async (dates: { from: string; to: string }, summary = rows, extra = '') => {
    const calls: unknown[][] = [];
    const db = {
      query: async (sql: string, args: unknown[]) => {
        calls.push(args);
        return { rows: sql.includes('mastery_summary') ? summary : rows.slice(0, 1) };
      },
    };
    const f = filters(new URLSearchParams(`from=${dates.from}&to=${dates.to}&interval=month${extra}`));
    const result = await masteryReport(db as never, f, 'britons', '100009', 'demo');
    return { games: result[0].games, calls };
  };
  const { from, to } = defaultRange();
  expect(await report({ from, to })).toEqual({ games: 1000, calls: [[null, from, to, 'britons']] });
  const exact = ['britons', null, from, to, null, null, null, false];
  // A day the worker has not stored yet falls back to the exact query.
  expect(await report({ from, to }, [])).toEqual({ games: 400, calls: [[null, from, to, 'britons'], exact] });
  expect((await report({ from, to }, rows, '&map=arabia')).calls).toEqual([
    ['britons', null, from, to, 'arabia', null, null, false],
  ]);
  const month = recentDates(30);
  expect((await report(month)).calls).toEqual([
    ['britons', null, month.from, month.to, null, null, null, false],
  ]);
});

test.skipIf(!process.env.DEMO_DATABASE_URL)(
  'daily defaults match the exact filtered query on seeded history',
  async () => {
    const db = new pg.Client({ connectionString: process.env.DEMO_DATABASE_URL });
    await db.connect();
    try {
      expect((await db.query('select current_database() name')).rows[0].name).toMatch(/_demo$/);
      for (const patch of ['all', '100009']) {
        const get = (params: string, detail = '') =>
          masteryReport(
            db,
            filters(new URLSearchParams('patch=' + patch + params)),
            detail,
            '100009',
            'demo',
          );
        const fast = await get('', 'britons');
        expect(fast).toHaveLength(1);
        expect(await get('&min=0&max=3000', 'britons')).toEqual(fast);
        expect(await get('&cuts=1200', 'britons')).toEqual(fast);
        const filtered = await get('&map=arabia&mirrors=1&min=800&max=1500', 'britons');
        expect(filtered[0].games).toBeLessThan(fast[0].games);
      }
      const recent = (params = '') => {
        const { from, to } = defaultRange();
        const f = filters(new URLSearchParams(`from=${from}&to=${to}${params}`));
        return masteryReport(db, f, '', '100009', 'demo');
      };
      expect(await recent('&min=0&max=3000')).toEqual(await recent());
      const f = filters(new URLSearchParams('from=2025-01-01&to=2025-01-31&interval=week'));
      const jan = await masteryReport(db, f, 'britons', '100009', 'demo');
      expect(jan).toEqual(
        await masteryReport(db, filters(new URLSearchParams('patch=100001')), 'britons', '100009', 'demo'),
      );
    } finally {
      await db.end();
    }
  },
);
