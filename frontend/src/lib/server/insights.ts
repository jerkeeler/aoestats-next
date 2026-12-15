import type { Pool } from 'pg';
import type { filters } from '../filters';
import { cached } from './cache';

import { comparisonWindow, type InsightRow } from '../insightSeries';
export type { InsightRow } from '../insightSeries';

export async function insightRows(
  db: Pool,
  version: string | undefined,
  f: ReturnType<typeof filters>,
  patches: string[],
  selected: string[] = comparisonWindow(patches, f.patch),
): Promise<InsightRow[]> {
  if (!selected.length) return [];
  const summary = !!version && !f.map;
  const args: unknown[] = [f.mode, selected.filter((patch) => patch !== 'Unassigned').map(Number)];
  function bind(v: unknown) {
    args.push(v);
    return '$' + args.length;
  }
  const predicates = [
    'g.mode=$1',
    selected.includes('Unassigned')
      ? '(g.patch=any($2::int[]) or g.patch is null)'
      : 'g.patch=any($2::int[])',
    ...(summary ? ["g.kind='civs'"] : ['g.size>1', 'g.seconds between 300 and 10800']),
  ];
  if (!f.mirrors) predicates.push('not g.mirror');
  if (f.min !== null) predicates.push('g.elo>' + bind(f.min));
  if (f.max !== null) predicates.push('g.elo<=' + bind(f.max));
  if (f.map) predicates.push('g.map=' + bind(f.map));
  const cuts = f.cuts.length ? bind(f.cuts) : null;
  const band = cuts
    ? `width_bucket(g.elo,${cuts}::float8[]) - case when g.elo=any(${cuts}::float8[]) then 1 else 0 end`
    : '0';
  const id = summary ? 'g.name' : 's.civ';
  const source = summary ? 'elo_stats g' : 'game g join seat s on s.game=g.id';
  const sql = `select coalesce(g.patch::text,'Unassigned') as patch, coalesce(c.slug,'unknown-'||${id}) name,
    ${band} bucket,
    ${summary ? 'sum(g.games)' : 'count(distinct g.id)'}::int games,
    ${summary ? 'sum(g.picks)::int picks, sum(g.wins)::int wins' : 'count(*)::int picks, count(*) filter(where s.won)::int wins'}
    from ${source} left join catalog c on c.id=${id}
    where ${predicates.join(' and ')}
    group by 1,2,3`;
  return cached(version, [sql, args], async () => (await db.query<InsightRow>(sql, args)).rows);
}
