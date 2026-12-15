import { test, expect } from 'vitest';
import { legacyQuery, reduxStats } from '../src/lib/legacy';
test('old grouping and Elo requests select the Redux default interval', () => {
  const params = legacyQuery(new URLSearchParams('grouping=random_map&elo_range=medium'))!;
  expect(Object.fromEntries(params)).toMatchObject({ mode: 'random_map', min: '1000', max: '1300' });
  expect(legacyQuery(new URLSearchParams('elo_range=x'))).toBeNull();
  expect(legacyQuery(new URLSearchParams('elo_range=all&cuts=900'))).toBeNull();
});
test('legacy summaries use fractions and original field names', () => {
  const row = { name: 'britons', games: 9, picks: 10, rate: 60, share: 12, wins: 6, bucket: 0 };
  expect(
    reduxStats({ matches: 20, f: { mode: 'random_map', patch: '123' }, rows: { civs: [row] } }, 'medium')[0],
  ).toMatchObject({
    grouping: 'random_map',
    patch: 123,
    total_games: 20,
    civ_stats: { britons: { win_rate: 0.6, play_rate: 0.12, num_games: 10 } },
  });
});
