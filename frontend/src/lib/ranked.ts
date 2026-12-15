import { frame, type InsightRow, type Sample } from './insightSeries';
import type { Row } from './server/stats';

export type Movement = { patch: string; previous: string; change: number | null };
export type DetailStats =
  | { kind: 'maps'; share: number; total: number; games: number }
  | {
      kind: 'civs';
      share: number;
      total: number;
      picks: number;
      wins: number;
      rank: number;
      movement?: Movement;
      mean: number;
    };

// Positions belong to the complete filtered population. Searching a table or
// sorting another column must never change a civilization's win-rate rank.
export function byWinRate(rows: Sample[], bucket = -1) {
  return frame('', rows, bucket).points.sort((a, b) => b.rate - a.rate);
}

function population(rows: Sample[]) {
  const sorted = byWinRate(rows);
  const total = sorted.reduce((n, p) => n + p.picks, 0);
  return new Map(
    sorted.map(({ name, picks, wins, share }, i) => [name, { picks, wins, total, rank: i + 1, share }]),
  );
}

function movement(rows: InsightRow[], releases: string[]) {
  const [patch, previous] = releases;
  const before = population(rows.filter((r) => r.patch === previous));
  const current = population(rows.filter((r) => r.patch === patch));
  return (name: string): Movement | undefined => {
    if (!previous) return;
    const a = before.get(name)?.rank,
      b = current.get(name)?.rank;
    return { patch, previous, change: a && b ? a - b : null };
  };
}

export function rankRows(rows: Row[], comparison: InsightRow[], releases: string[]) {
  for (const bucket of new Set(rows.map((r) => r.bucket))) {
    const selected = rows.filter((r) => r.bucket === bucket);
    const cohort = population(selected);
    const delta = movement(
      comparison.filter((r) => r.bucket === bucket),
      releases,
    );
    for (const r of selected) {
      r.rank = cohort.get(r.name)!.rank;
      r.movement = delta(r.name);
    }
  }
}

function groups(rows: InsightRow[], key: (r: InsightRow) => string) {
  const sets = new Map<string, InsightRow[]>();
  for (const r of rows) {
    const k = key(r);
    if (!sets.has(k)) sets.set(k, []);
    sets.get(k)!.push(r);
  }
  return sets;
}

// The denominator always includes every civilization, even though the chart
// only plots one. Recompute ranks after combining bands, never average ranks.
export function civProfile(
  all: InsightRow[],
  name: string,
  patch: string,
  releases: string[],
  mean: number,
  cuts: boolean,
) {
  const selected = patch === 'all' ? all : all.filter((r) => r.patch === patch);
  const civ = population(selected).get(name);
  if (!civ) return;
  const detailStats: DetailStats = { kind: 'civs', ...civ, mean, movement: movement(all, releases)(name) };
  function point(label: string, bucket: number, entries: InsightRow[]): Row {
    const v = population(entries).get(name);
    const picks = v?.picks ?? 0,
      wins = v?.wins ?? 0;
    return {
      name: label,
      bucket,
      picks,
      wins,
      games: 0,
      rank: v?.rank,
      share: v?.share ?? 0,
      rate: picks ? (100 * wins) / picks : 0,
      population: entries.reduce((n, r) => n + r.picks, 0),
    };
  }
  const patches: Row[] = [];
  for (const [release, entries] of groups(all, (r) => r.patch)) {
    // Older games still contribute to the all-patch totals and Elo distribution.
    if (release !== 'Unassigned' && !releases.includes(release)) continue;
    patches.push(point(release, -1, entries));
    if (cuts) {
      for (const [band, subset] of groups(entries, (r) => String(r.bucket))) {
        patches.push(point(release, Number(band), subset));
      }
    }
  }
  const rating = [...groups(selected, (r) => String(r.bucket))].map(([key, entries]) =>
    point(key, Number(key), entries),
  );
  return { detailStats, patches, rating };
}

export function clock(seconds: number) {
  const rounded = Math.round(seconds);
  return Math.floor(rounded / 60) + ':' + String(rounded % 60).padStart(2, '0');
}

export function mapQuery(query: string) {
  const params = new URLSearchParams(query);
  params.delete('map');
  return params.size ? '?' + params : '';
}
