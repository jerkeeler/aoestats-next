import type { Client, Pool } from 'pg';

export type Activity = { hours: number[]; days: number[]; start: string; today: string };

export async function gameActivity(db: Pool | Client, now = new Date()): Promise<Activity> {
  const today = now.toISOString().slice(0, 10);
  // Use the same UTC day for both windows, even across midnight. Tournaments
  // have separate publication rules and never enter the ranked summaries.
  const { rows } = await db.query<Activity>(
    `with bounds as (
       select $1::date as today, greatest(date '2026-11-01',
         ($1::date - interval '2 years')::date + 1) as start
     ), hourly as (
       select hour,sum(games) as games from game_hour, bounds
       where day between today-89 and today
         and (patch is null or patch in (select number from patch where published))
       group by hour
       union all
       select extract(hour from g.started at time zone 'UTC'),count(*)
       from game g join event e on e.id=g.event cross join bounds
       where g.mode='tournament' and e.published and (e.main or g.stage='qualifiers')
         and g.started >= (today-89)::timestamp at time zone 'UTC'
         and g.started < (today+1)::timestamp at time zone 'UTC'
       group by 1
     ), daily as (
       select day,sum(ranked) as games from game_hour, bounds
       where day between start and today
         and (patch is null or patch in (select number from patch where published))
       group by day
     )
     select start::text,today::text,
       array(select coalesce(sum(games),0)::int from generate_series(0,23) h
             left join hourly on hour=h group by h order by h) hours,
       array(select coalesce(games,0)::int from generate_series(0,today-start) i
             left join daily on day=start+i order by i) days
     from bounds`,
    [today],
  );
  return rows[0];
}
