import { expect, test } from 'vitest';
import { filters } from '../src/lib/filters';
import { rankedQuery, selectionTitle } from '../src/lib/navigation';
import {
  epochDay,
  previousPeriod,
  periodTick,
  periodLabel,
  recentDates,
  timeFrames,
  type Interval,
} from '../src/lib/time';

const params = 'from=2024-02-29&to=2024-04-02';
test.each([
  'from=2024-03-01',
  'to=2024-03-01',
  'interval=week',
  'from=2024-01-01&to=2023-12-31',
  'from=2025-02-29&to=2025-03-02',
  'from=2024-13-01&to=2025-01-01',
  params + '&interval=day',
  params + '&interval=constructor',
  params + '&patch=all',
  params + '&patch=1',
  'from=2000-01-01&to=2024-01-01&interval=week',
])('rejects invalid or conflicting dates %s', (query) => {
  expect(() => filters(new URLSearchParams(query))).toThrow();
});

test('ranked links keep the entire range and only one time filter', () => {
  const f = filters(new URLSearchParams(params + '&map=arena&cuts=1000,1200'));
  expect(f.patch).toBe('');
  expect(f.range?.interval).toBe('week');
  expect(rankedQuery(f)).toBe('?' + params + '&interval=week&cuts=1000%2C1200&map=arena');
  expect(selectionTitle(f)).toContain('2024-02-29 – 2024-04-02');
  expect(epochDay('1970-01-02')).toBe(1);
  expect(recentDates(7, new Date('2024-03-01T01:00Z'))).toEqual({ from: '2024-02-24', to: '2024-03-01' });
});

test.each<[Interval, string[]]>([
  ['week', ['2024-02-29', '2024-03-07', '2024-03-14', '2024-03-21', '2024-03-28']],
  ['fortnight', ['2024-02-29', '2024-03-14', '2024-03-28']],
  ['month', ['2024-02-29', '2024-03-01', '2024-04-01']],
  ['quarter', ['2024-02-29', '2024-04-01']],
  ['year', ['2024-02-29']],
])('clips %s to UTC date boundaries', (interval, expected) => {
  const range = filters(new URLSearchParams(params + '&interval=' + interval)).range!;
  const starts = timeFrames(range);
  expect(starts).toEqual(expected);
  expect(periodLabel(starts, starts.length - 1, range.to)).toBe(expected.at(-1) + ' – 2024-04-02');
  if (interval === 'month') expect(periodLabel(starts, 0, range.to)).toBe(range.from);
});
test('calendar boundaries span years and include the last day', () => {
  const range = { from: '2024-12-31', to: '2025-01-01' };
  for (const interval of ['month', 'quarter', 'year'] as const)
    expect(timeFrames({ ...range, interval })).toEqual([range.from, range.to]);
});

test('distinguishes years and quarters on the timeline', () => {
  const day = '2025-12-12';
  expect(periodTick(day, 'year')).toBe('2025');
  expect(periodTick(day, 'quarter')).toBe('Q4 ’25');
  expect(periodTick(day, 'month')).toBe('2025-12');
  expect(periodTick(day, 'week')).toBe('12-12');
});

test('previous calendar periods end before the current UTC period', () => {
  const now = new Date('2024-03-04T00:01:00Z');
  expect(previousPeriod('week', now)).toEqual({ from: '2024-02-26', to: '2024-03-03' });
  expect(previousPeriod('month', now)).toEqual({ from: '2024-02-01', to: '2024-02-29' });
  expect(previousPeriod('quarter', now)).toEqual({ from: '2023-10-01', to: '2023-12-31' });
  expect(previousPeriod('year', now)).toEqual({ from: '2023-01-01', to: '2023-12-31' });
});
