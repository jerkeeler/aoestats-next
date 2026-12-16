import type { Row } from './server/stats';
// Default Redux EloRange brackets. Unbounded endpoints are represented by null.
const brackets = new Map<string, [number | null, number | null]>([
  ['all', [null, null]],
  ['low', [null, 800]],
  ['med_low', [800, 1000]],
  ['medium', [1000, 1300]],
  ['med_high', [1300, 2000]],
  ['high', [2000, null]],
]);
export function legacyQuery(input: URLSearchParams) {
  const q = new URLSearchParams(input);
  const range = q.get('elo_range') || 'all';
  const pair = brackets.get(range);
  if (!pair || ['min', 'max', 'cuts'].some((key) => q.has(key))) return null;
  if (q.get('grouping')) q.set('mode', q.get('grouping')!);
  if (pair[0] !== null) q.set('min', String(pair[0]));
  if (pair[1] !== null) q.set('max', String(pair[1]));
  return q;
}
export function reduxStats(
  data: { matches: number; f: { mode: string; patch: string }; rows: Record<string, Row[]> },
  range: string,
) {
  return [
    {
      patch: !data.f.patch || data.f.patch === 'all' ? null : Number(data.f.patch),
      grouping: data.f.mode,
      elo_grouping: range,
      total_games: data.matches,
      civ_stats: Object.fromEntries(
        (data.rows.civs || []).map((r, i) => [
          r.name,
          {
            civ_name: r.name,
            num_games: r.picks,
            wins: r.wins,
            win_rate: r.rate / 100,
            play_rate: r.share / 100,
            rank: i + 1,
          },
        ]),
      ),
      map_stats: Object.fromEntries(
        (data.rows.maps || []).map((r) => [
          r.name,
          { map_name: r.name, num_games: r.games, play_rate: r.share / 100 },
        ]),
      ),
    },
  ];
}
