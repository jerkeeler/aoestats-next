import type { Pool } from 'pg';
import type { filters } from '../filters';
import { cached } from './cache';

import type { InsightRow } from '../insightSeries';
export type { InsightRow } from '../insightSeries';

export async function insightRows(
  db: Pool,
  version: string | undefined,
  f: ReturnType<typeof filters>,
  selected: string[],
): Promise<InsightRow[]> {
  if (!selected.length) return [];
  const summary = !!version && !f.map && !f.range;
  const args: unknown[] = [f.mode];
  function bind(v: unknown) {
    args.push(v);
    return '$' + args.length;
  }
  const predicates = [
    'g.mode=$1',
    ...(summary ? ["g.kind='civs'"] : ['g.size>1', 'g.seconds between 300 and 10800']),
  ];
  let frame = "coalesce(g.patch::text,'Unassigned')";
  if (f.range) {
    const starts = selected.slice().reverse();
    const ids = bind(starts);
    const dates = bind(starts.map((day) => day + 'T00:00:00Z'));
    frame = '(' + ids + '::text[])[width_bucket(g.started,' + dates + '::timestamptz[])]';
    predicates.push(
      'g.started>=' + bind(starts[0] + 'T00:00:00Z'),
      'g.started<' + bind(f.range.to + 'T00:00:00Z') + "::timestamptz + interval '24 hours'",
      '(g.patch is null or g.patch in (select number from patch where published))',
    );
  } else {
    const ids = bind(selected.filter((patch) => patch !== 'Unassigned').map(Number));
    const published = 'g.patch=any(' + ids + '::int[])';
    predicates.push(selected.includes('Unassigned') ? '(' + published + ' or g.patch is null)' : published);
  }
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
  const sql = `select ${frame} as patch, coalesce(c.slug,'unknown-'||${id}) name,
    ${band} bucket,
    ${summary ? 'sum(g.games)' : 'count(distinct g.id)'}::int games,
    ${summary ? 'sum(g.picks)::int picks, sum(g.wins)::int wins' : 'count(*)::int picks, count(*) filter(where s.won)::int wins'}
    from ${source} left join catalog c on c.id=${id}
    where ${predicates.join(' and ')}
    group by 1,2,3`;
  return cached(version, [sql, args], async () => (await db.query<InsightRow>(sql, args)).rows);
}
