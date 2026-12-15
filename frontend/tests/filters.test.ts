import { test, expect } from 'vitest';
import { filters, label, band } from '../src/lib/filters';
test('optional Elo bounds include zero', () => {
  expect(filters(new URLSearchParams('min=0&max=1700&cuts=900,1200'))).toMatchObject({
    min: 0,
    max: 1700,
    cuts: [900, 1200],
  });
  expect(filters(new URLSearchParams()).min).toBeNull();
});
test.each([
  'cuts=2,1',
  'cuts=1,1',
  'cuts=,',
  'cuts=0.5',
  'min=900&max=900',
  'max=5&cuts=6',
  'min=-1',
  'cuts=1000%27',
])('invalid range %s', (s) => expect(() => filters(new URLSearchParams(s))).toThrow());
test('unmapped IDs remain distinct', () => expect(label('unknown-redux:404')).toBe('Unknown · redux:404'));
test('bucket labels', () =>
  expect([0, 1, 2].map((i) => band(i, [900, 1100]))).toEqual(['≤ 900', '> 900 to 1100', '> 1100']));
