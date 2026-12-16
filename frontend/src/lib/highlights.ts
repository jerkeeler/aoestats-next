import type { Row } from './server/stats';

export type Combined = {
  name: string;
  picks: number;
  wins: number;
  games: number;
  rate: number;
  share: number;
  gameShare: number;
};

// Merge Elo bands by name. Share counts picks and gameShare counts games.
export function combine(entries: Row[]): Combined[] {
  const out = new Map<string, { name: string; picks: number; wins: number; games: number }>();
  let picks = 0,
    games = 0;
  for (const r of entries) {
    const v = out.get(r.name) ?? { name: r.name, picks: 0, wins: 0, games: 0 };
    v.picks += r.picks;
    v.wins += r.wins;
    v.games += r.games;
    picks += r.picks;
    games += r.games;
    out.set(r.name, v);
  }
  return [...out.values()].map((v) => ({
    ...v,
    rate: (100 * v.wins) / v.picks,
    share: (100 * v.picks) / picks,
    gameShare: (100 * v.games) / games,
  }));
}
