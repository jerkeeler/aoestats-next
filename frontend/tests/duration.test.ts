import { expect, test } from 'vitest';
import { durationBins, durationEdges } from '../src/lib/duration';

const row = (name: string, games: number, wins: number, bucket = 0) => ({
  name,
  games,
  picks: games * 2,
  wins,
  bucket,
  rate: 0,
  share: 0,
});

test('civ pages use five per-mode bins and map pages keep 10-minute bins', () => {
  expect(durationEdges('civs', 'random_map')).toEqual([25, 35, 45, 55]);
  expect(durationEdges('civs', 'empire_wars')).toEqual([15, 25, 35, 45]);
  expect(durationEdges('civs', 'unknown_mode')).toEqual([25, 35, 45, 55]);
  expect(durationEdges('maps', 'empire_wars')).toEqual([10, 20, 30, 40, 50, 60, 70, 80, 90]);
});

test('bins start at each edge and the last bin is open-ended', () => {
  const rows = [
    row('5–10 min', 1, 1),
    row('20–25 min', 2, 1),
    row('25–30 min', 4, 2),
    row('50–55 min', 8, 8),
    row('55–60 min', 16, 0),
    row('180–185 min', 32, 16),
  ];
  const bins = durationBins(rows, [25, 35, 45, 55]);
  expect(bins.map((b) => b.label)).toEqual(['5–25', '25–35', '35–45', '45–55', '55+']);
  expect(bins.map((b) => b.start)).toEqual([5, 25, 35, 45, 55]);
  expect(bins.map((b) => b.games)).toEqual([3, 4, 0, 8, 48]);
  expect(bins.map((b) => b.picks)).toEqual([6, 8, 0, 16, 96]);
  expect(bins.map((b) => b.rate)).toEqual([(100 * 2) / 6, 25, 0, 50, (100 * 16) / 96]);
});

test('10-minute map bins match the previous chart', () => {
  const bins = durationBins(
    [row('5–10 min', 1, 0), row('85–90 min', 1, 0), row('95–100 min', 1, 0)],
    durationEdges('maps', ''),
  );
  expect(bins.map((b) => b.label)).toEqual([
    '5–10',
    '10–20',
    '20–30',
    '30–40',
    '40–50',
    '50–60',
    '60–70',
    '70–80',
    '80–90',
    '90+',
  ]);
  expect(bins.map((b) => b.games)).toEqual([1, 0, 0, 0, 0, 0, 0, 0, 1, 1]);
});

test('an Elo band selection counts only that band', () => {
  const bins = durationBins([row('30–35 min', 3, 1, 0), row('30–35 min', 5, 2, 1)], [25, 35, 45, 55], 1);
  expect(bins[1]).toMatchObject({ games: 5, wins: 2, picks: 10 });
});
