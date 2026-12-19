import { interval } from './interval';
import type { Pair } from './server/stats';

export type MapPick = { name: string; map: string; bucket: number; picks: number; wins: number };
export type TeamRow = {
  name: string;
  partner: string;
  size: number;
  bucket: number;
  teams: number;
  wins: number;
};
type RecordCounts = { n: number; w: number };
export type Cell = RecordCounts & {
  rate: number;
  baseline?: number;
  margin?: number;
  share?: number;
  thin: boolean;
};

function add(counts: Map<string, RecordCounts>, key: string, n: number, w: number) {
  const total = counts.get(key) ?? { n: 0, w: 0 };
  total.n += n;
  total.w += w;
  counts.set(key, total);
}

function cell({ n, w }: RecordCounts): Cell {
  return { n, w, rate: (100 * w) / n, thin: n < 20 };
}

export function opponentMatrix(pairs: Pair[], bucket: number) {
  const totals = new Map<string, RecordCounts>();
  for (const p of pairs) {
    if (bucket === -1 || bucket === p.bucket) add(totals, p.name + '/' + p.opponent, p.pairs, p.wins);
  }
  return new Map([...totals].map(([key, counts]) => [key, cell(counts)]));
}

export function mapMatrix(rows: MapPick[], bucket: number) {
  const counts = new Map<string, RecordCounts>();
  const civs = new Map<string, RecordCounts>();
  const maps = new Map<string, number>();
  for (const { name, map, bucket: band, picks, wins } of rows) {
    if (bucket !== -1 && bucket !== band) continue;
    add(counts, name + '/' + map, picks, wins);
    add(civs, name, picks, wins);
    maps.set(map, (maps.get(map) ?? 0) + picks);
  }
  const cells = new Map<string, Cell>();
  for (const [key, total] of counts) {
    const [name, map] = key.split('/');
    cells.set(key, {
      ...cell(total),
      baseline: cell(civs.get(name)!).rate,
      share: (100 * total.n) / maps.get(map)!,
    });
  }
  return { cells, names: rankedNames(civs) };
}

function rankedNames(totals: Map<string, RecordCounts>) {
  return [...totals.keys()].sort(
    (a, b) => cell(totals.get(b)!).rate - cell(totals.get(a)!).rate || a.localeCompare(b),
  );
}

function rateMargin({ n, w, rate }: Cell) {
  // At either extreme the normal approximation gives zero width. Use the Wilson distance instead.
  if (w === 0 || w === n) return interval(0, n)[1];
  return 1.96 * Math.sqrt((rate * (100 - rate)) / n);
}

function teamCell(pair: RecordCounts, left: RecordCounts, right: RecordCounts) {
  const together = cell(pair);
  // Exclude shared teams from both individual win rates.
  if (left.n === pair.n || right.n === pair.n) return { ...together, thin: true };
  const a = cell({ n: left.n - pair.n, w: left.w - pair.w });
  const b = cell({ n: right.n - pair.n, w: right.w - pair.w });
  together.baseline = Math.min(100, Math.max(0, a.rate + b.rate - 50));
  together.margin = Math.hypot(rateMargin(together), rateMargin(a), rateMargin(b));
  together.thin ||= a.thin || b.thin;
  return together;
}

export function teamMatrix(
  rows: TeamRow[],
  size: number,
  bucket: number,
  order: 'rate' | 'synergy' = 'rate',
) {
  const totals = new Map<string, RecordCounts>();
  const pairs = new Map<string, RecordCounts>();
  for (const row of rows) {
    if (row.size !== size || (bucket !== -1 && row.bucket !== bucket)) continue;
    if (row.name === row.partner) add(totals, row.name, row.teams, row.wins);
    else add(pairs, row.name + '/' + row.partner, row.teams, row.wins);
  }
  const cells = new Map<string, Cell>();
  const scores = new Map<string, number>();
  for (const [key, pair] of pairs) {
    const [a, b] = key.split('/');
    const value = teamCell(pair, totals.get(a)!, totals.get(b)!);
    cells.set(key, value);
    cells.set(b + '/' + a, value);
    if (order !== 'synergy' || value.thin) continue;
    const direction = synergyDirection(value);
    scores.set(a, (scores.get(a) ?? 0) + direction);
    scores.set(b, (scores.get(b) ?? 0) + direction);
  }
  const names = rankedNames(totals);
  // Stable sort keeps win rate and then name as tie breakers.
  if (order === 'synergy') names.sort((a, b) => (scores.get(b) ?? 0) - (scores.get(a) ?? 0));
  return { cells, names };
}

export function synergyDirection({ rate, baseline, margin }: Cell) {
  if (baseline === undefined || margin === undefined || Math.abs(rate - baseline) <= margin) return 0;
  return Math.sign(rate - baseline);
}

export function difference(value: Cell) {
  if (value.baseline === undefined) return '—';
  const delta = (value.rate - value.baseline).toFixed(1);
  const margin = value.margin === undefined ? '' : ' ±' + value.margin.toFixed(1);
  return (Number(delta) > 0 ? '+' : '') + delta + margin + ' pp';
}
