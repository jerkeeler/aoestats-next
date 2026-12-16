import type { Row } from './server/stats';

// Reports count games in 5-minute bins named by their first minute, such as "25–30 min".
export const BIN_SECONDS = 300;
// Ranked reports include games up to 10,800 seconds, so the last bin starts at 180 minutes.
export const BIN_NAMES = Array.from({ length: 37 }, (_, i) => i * 5 + '–' + (i + 1) * 5 + ' min');

// Each civilization chart splits a mode's games into roughly equal fifths. The edges are
// quintiles of eligible games on the December 2026 production patch, rounded to 5 minutes.
const CIV_EDGES: Record<string, number[]> = {
  random_map: [25, 35, 45, 55],
  team_random_map: [30, 40, 50, 60],
  co_random_map: [30, 40, 50, 60],
  co_team_random_map: [30, 45, 55, 65],
  empire_wars: [15, 25, 35, 45],
  team_empire_wars: [15, 25, 35, 45],
  death_match: [10, 15, 25, 35],
  team_death_match: [10, 15, 25, 35],
};
const MAP_EDGES = [10, 20, 30, 40, 50, 60, 70, 80, 90];
// Ranked games shorter than 5 minutes never reach a report.
const FIRST_MINUTE = 5;

export type DurationBin = {
  start: number;
  label: string;
  games: number;
  picks: number;
  wins: number;
  rate: number;
};

export function durationEdges(page: string, mode: string) {
  return page === 'civs' ? (CIV_EDGES[mode] ?? CIV_EDGES.random_map) : MAP_EDGES;
}

// Fold 5-minute report rows into display bins that start at each edge. The last bin is open-ended.
export function durationBins(rows: Row[], edges: number[], bucket = -1): DurationBin[] {
  const bins = [FIRST_MINUTE, ...edges].map((start, i) => ({
    start,
    label: i === edges.length ? start + '+' : start + '–' + edges[i],
    games: 0,
    picks: 0,
    wins: 0,
    rate: 0,
  }));
  for (const r of rows) {
    if (bucket !== -1 && r.bucket !== bucket) continue;
    const minute = parseInt(r.name);
    const bin = bins[edges.filter((edge) => edge <= minute).length];
    bin.games += r.games;
    bin.picks += r.picks;
    bin.wins += r.wins;
  }
  return bins.map((b) => ({
    ...b,
    rate: b.picks ? (100 * b.wins) / b.picks : 0,
  }));
}
