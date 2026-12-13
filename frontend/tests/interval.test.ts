import { test, expect } from 'vitest';
import { interval } from '../src/lib/interval';
test('Wilson intervals reflect sample size and extreme outcomes', () => {
  expect(interval(0, 1)[1]).toBeCloseTo(79.35, 2);
  expect(interval(50, 100)[0]).toBeCloseTo(40.38, 2);
  expect(interval(5, 10)[1]).toBeGreaterThan(interval(50, 100)[1]);
  expect(interval(1, 1)[0]).toBeCloseTo(20.65, 2);
});
