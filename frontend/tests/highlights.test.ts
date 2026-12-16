import { expect, test } from 'vitest';
import { combine } from '../src/lib/highlights';

test('merges Elo bands and reports pick and game shares separately', () => {
  const rows = [
    {
      name: 'arabia',
      bucket: 0,
      games: 30,
      picks: 60,
      wins: 30,
      rate: 0,
      share: 0,
    },
    {
      name: 'arabia',
      bucket: 1,
      games: 10,
      picks: 20,
      wins: 10,
      rate: 0,
      share: 0,
    },
    // Team games add more picks per game, so pick share and game share differ.
    {
      name: 'arena',
      bucket: 0,
      games: 10,
      picks: 80,
      wins: 40,
      rate: 0,
      share: 0,
    },
  ];
  const [arabia, arena] = combine(rows);
  expect(arabia).toMatchObject({
    games: 40,
    picks: 80,
    wins: 40,
    share: 50,
    gameShare: 80,
  });
  expect(arena).toMatchObject({ games: 10, share: 50, gameShare: 20 });
});
