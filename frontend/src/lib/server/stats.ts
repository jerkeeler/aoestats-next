import type { MapPick, TeamRow } from '../matrix';
import { markdownSource, renderChangelog, type ChangelogText } from '../changelog';
import { backups } from './backups';
import { cached } from './cache';
import { db } from './db';
import { hasBlocks, rankedReport } from './blocks';
import { insightRows, type InsightRow } from './insights';
import { masteryReport } from './mastery';
import type { Curve } from '../mastery';
import { DATABASE_URL } from '$app/env/private';
import { error } from '@sveltejs/kit';
import { civProfile, rankRows, type DetailStats, type Movement } from '../ranked';
import { comparisonWindow } from '../insightSeries';
import { defaultRange, timeFrames } from '../time';
import { chartBands, filters, dimensions } from '../filters';

export async function statsReady() {
  const result = await db.query('select 1 from stats_state limit 1');
  return result.rowCount === 1;
}

const minimaps = Object.keys(
  import.meta.glob('/static/maps/*.webp', { query: '?url', import: 'default' }),
).map((path) => path.split('/').pop()!.slice(0, -5));

// One shared catalog per stats revision, independent of the current Elo, mode and patch.
let catalog: { version: string | undefined; expires: number; names: Promise<string[]> } | undefined;
export function mapCatalog(version: string | undefined, blocks = false) {
  if (catalog && catalog.version === version && Date.now() < catalog.expires) return catalog.names;
  const source = blocks
    ? 'select distinct unnest(maps) name from ranked_block'
    : version
      ? "select distinct name from elo_stats where kind='maps'"
      : "select distinct map as name from game where mode not in ('custom','tournament','unclassified')";
  const names = cached(version, ['map-options', source], async () => {
    const result = await db.query<{ name: string }>(source);
    return result.rows.map((r) => r.name).filter(Boolean);
  });
  catalog = { version, expires: Date.now() + 300000, names };
  names.catch(() => {
    if (catalog?.names === names) catalog = undefined;
  });
  return names;
}
const fields: Record<string, string> = {
  civs: 'civ',
  maps: 'map',
  players: 'participant',
  // Match the 5-minute bins in duration.ts.
  duration: "(floor(seconds/300)*5)::int::text || '–' || (floor(seconds/300)*5+5)::int::text || ' min'",
  opponent: 'opponent',
};
export type Pair = { name: string; opponent: string; pairs: number; wins: number; bucket: number };
export type Row = {
  kind?: string;
  name: string;
  games: number;
  picks: number;
  wins: number;
  rate: number;
  share: number;
  bucket: number;
  mean?: number;
  rank?: number;
  movement?: Movement;
  population?: number;
};
// Compatibility for older schemas without the collector-maintained directory.
let legacy: { until: number; modes: Promise<string[]> } | undefined;
function legacyModes() {
  if (legacy && legacy.until > Date.now()) return legacy.modes;
  const modes = db
    .query(
      "select distinct mode from game where mode not in ('custom','unclassified','tournament') order by mode",
    )
    .then((result) => result.rows.map((r) => String(r.mode)));
  legacy = { until: Date.now() + 900000, modes };
  modes.catch(() => {
    if (legacy?.modes === modes) legacy = undefined;
  });
  return modes;
}

// A ranked query without a patch or dates covers the default dates. The Redux
// API passes 'patch' to keep its original default of the latest release.
export async function report(path: string, q: URLSearchParams, defaultPeriod: 'dates' | 'patch' = 'dates') {
  if (!DATABASE_URL) throw new Error('Set DATABASE_URL before starting AoE Stats');
  const parts = path.split('/').filter(Boolean);
  const tournament = parts[0] === 'tournaments';
  const slug = tournament ? parts[1] || '' : '';
  const [page = 'overview', detail = ''] = parts.slice(slug ? 2 : 0);
  const info = ['faq', 'backups', 'api-info', 'changelog'].includes(page);
  if (
    parts.length > (slug ? 4 : 2) ||
    (detail && !dimensions.includes(page)) ||
    !(
      slug
        ? ['overview', 'maps', 'players', 'civs']
        : ['overview', 'civs', 'maps', 'insights', 'faq', 'backups', 'api-info', 'changelog', 'tournaments']
    ).includes(page)
  )
    error(404, 'Page not found');
  const events = (
    await db.query(
      'select id,name,starts::text,location,prize,main from event where published order by starts desc',
    )
  ).rows;
  const event = events.find((v) => v.id === slug);
  if (slug && !event) error(404, 'Tournament not found');
  const ranked = !tournament && !info;
  const calendar: { number: string; released: string | null }[] = ranked
    ? (
        await db.query(
          'select number::text as number, released::text as released from patch where published order by released desc nulls last, patch.number desc',
        )
      ).rows
    : [];
  const patches = calendar.map((p) => p.number);
  const history = ranked && page === 'civs' && !!detail;
  const state = ranked
    ? (
        await db.query(
          `select version,game_count as count,to_jsonb(s)->'ranked_modes' as modes,
             to_jsonb(s)->'ranked_days' as days,to_jsonb(s)->>'mastery_at' as mastery from stats_state s`,
        )
      ).rows[0]
    : undefined;
  const version: string | undefined = state?.version;
  const modes: string[] = ranked ? (state?.modes ?? (await legacyModes())) : [];
  let warning = '';
  let f: ReturnType<typeof filters>;
  try {
    f = filters(q);
  } catch (e) {
    warning = (e as Error).message;
    f = filters(new URLSearchParams());
  }
  if (!q.has('mode') && !modes.includes(f.mode)) f.mode = modes[0] || f.mode;
  if (ranked && modes.length && !modes.includes(f.mode)) error(400, 'Unknown ranked mode');
  if (!f.range && !f.patch) {
    const range = defaultRange();
    // A ladder without recent daily blocks starts on its latest patch instead.
    f.rolling =
      ranked && defaultPeriod === 'dates' && !!state?.days && (await hasBlocks(version, f.mode, range));
    if (f.rolling) f.range = range;
    else f.patch = history ? 'all' : patches[0] || 'all';
  }
  const periods = f.range ? timeFrames(f.range) : [];
  const recent = f.range ? periods.slice().reverse() : comparisonWindow(patches, f.patch);
  const changes =
    page === 'changelog'
      ? (
          await db.query<{ released: string; changes: ChangelogText }>(
            'select released::text,changes from news where released <= current_date order by news.released desc,id desc',
          )
        ).rows.map(({ released, changes }) => ({ released, html: renderChangelog(markdownSource(changes)) }))
      : [];
  const result = {
    detailStats: null as DetailStats | null,
    demo: DATABASE_URL?.split('?')[0].endsWith('_demo'),
    mapOptions:
      ranked && (page === 'civs' || page === 'insights' || f.map)
        ? [
            ...new Set([
              ...minimaps,
              ...(await mapCatalog(version, !!state?.modes)),
              ...(f.map ? [f.map] : []),
            ]),
          ].sort((a, b) => a.localeCompare(b))
        : [],
    eloBands: f.cuts.length ? f.cuts : chartBands,
    pairs: [] as Pair[],
    mapPicks: [] as MapPick[],
    teams: [] as TeamRow[],
    trends: [] as InsightRow[],
    mastery: null as { updated: string; curves: Curve[] } | null,
    drafts: [] as { name: string; picks: number; bans: number; first_picks: number }[],
    events,
    event,
    slug,
    page,
    detail,
    ranked,
    patches,
    periods,
    history: history && !f.range ? calendar.filter((p) => recent.includes(p.number)).reverse() : [],
    modes,
    f,
    warning,
    changes,
    weeks: page === 'backups' ? await backups() : [],
    rows: {} as Record<string, Row[]>,
    matches: 0,
    series: [] as { series: string; stage: string; map: string; winners: string; losers: string }[],
  };
  if (info || page === 'tournaments' || warning) return result;
  if (ranked && !f.range && f.patch !== 'all' && !patches.includes(f.patch)) error(400, 'Invalid patch');
  if (state?.mastery && f.mode === 'random_map' && (history || page === 'insights')) {
    result.mastery = {
      updated: new Date(state.mastery).toISOString(),
      curves: await masteryReport(db, f, detail, patches[0], state.mastery),
    };
  }
  if (state?.modes && (!f.range || state.days) && version && state.count != null) {
    const data = await rankedReport(version, { page, detail, f, recent, eloBands: result.eloBands });
    if (data) return { ...result, ...data };
  }
  const args: unknown[] = [];
  function bind(v: unknown) {
    args.push(v);
    return '$' + args.length;
  }
  const clauses = [];
  // Older summaries lack duration totals until the first upgraded refresh.
  const fast = ranked && !f.range && version && state.count != null && !detail && !f.map;
  let mapTotal = 0;
  const eligibility = fast ? [] : ['size>1', 'seconds between 300 and 10800'];
  if (slug) {
    if (['civs', 'maps'].includes(page) && !detail) {
      const d = await db.query(
        `select name,(value->>'picks')::int picks,(value->>'bans')::int bans,(value->>'first_picks')::int first_picks
   from draft cross join lateral jsonb_each(${page === 'civs' ? 'civs' : 'maps'}) as item(name,value)
   where event=$1 and stage=$2 and ((value->>'picks')::int>0 or (value->>'bans')::int>0) order by picks desc,bans desc,name`,
        [slug, event.main ? f.stage || 'all' : 'qualifiers'],
      );
      result.drafts = d.rows;
    }
    clauses.push('g.event=' + bind(slug));
    if (!event.main) clauses.push("stage='qualifiers'");
    if (f.stage)
      clauses.push(f.stage === 'main_event' ? "stage in ('group','knockout')" : 'stage=' + bind(f.stage));
  } else {
    clauses.push(
      "mode not in ('custom','unclassified','tournament')",
      ...eligibility,
      'mode=' + bind(f.mode),
    );
    clauses.push('(g.patch is null or exists(select from patch p where p.number=g.patch and published))');
    if (f.range) {
      clauses.push(
        'g.started>=' + bind(f.range.from + 'T00:00:00Z'),
        'g.started<' + bind(f.range.to + 'T00:00:00Z') + "::timestamptz + interval '24 hours'",
      );
    } else if (f.patch !== 'all') {
      clauses.push('g.patch=' + bind(Number(f.patch)));
    }
    if (!f.mirrors) clauses.push('not mirror');
    if (f.min !== null) clauses.push('elo>' + bind(f.min));
    if (f.max !== null) clauses.push('elo<=' + bind(f.max));
    if (page === 'maps' && detail) {
      // The selected map is the numerator. All maps in this ladder, patch and
      // rating range form the denominator, even if the same map is in the URL.
      const conditions = version && !f.range ? clauses.filter((c) => !eligibility.includes(c)) : clauses;
      const totalSQL =
        version && !f.range
          ? "select coalesce(sum(games),0)::int n from elo_stats g where kind='maps' and " +
            conditions.join(' and ')
          : 'select count(*)::int n from game g where ' + conditions.join(' and ');
      mapTotal = await cached(
        version,
        [totalSQL, args],
        async () => (await db.query(totalSQL, args)).rows[0].n,
      );
    }
    if (f.map && !(page === 'maps' && detail)) clauses.push('map=' + bind(f.map));
  }
  const where = clauses.join(' and ');
  const civ = "coalesce(c.slug,'unknown-'||s.civ)";
  if (slug) {
    result.series = (
      await db.query(
        `select series,stage,map,string_agg(participant,', ' order by participant) filter(where won) winners,string_agg(participant,', ' order by participant) filter(where not won) losers from game g join seat s on s.game=g.id where ${where} ${detail ? 'and g.id in (select s.game from seat s left join catalog c on c.id=s.civ where ' + (page === 'civs' ? civ : page === 'players' ? 'participant' : 'g.map') + '=' + bind(detail) + ')' : ''} group by g.id,series,stage,map,started order by started desc,g.id`,
        args,
      )
    ).rows;
    if (detail) args.pop();
  }
  // width_bucket includes the lower endpoint. Redux includes the upper one.
  const cutoffs = ranked && f.cuts.length ? bind(f.cuts) : null;
  const bucket = cutoffs
    ? `width_bucket(elo,${cutoffs}::float8[]) - case when elo=any(${cutoffs}::float8[]) then 1 else 0 end`
    : '0';
  const games = fast ? where + ' and size>1 and seconds between 300 and 10800' : where;
  if (ranked && page === 'maps' && !detail) {
    const sql = `select ${civ} name, g.map, ${bucket} bucket, count(*)::int picks,
      count(*) filter(where s.won)::int wins
      from game g join seat s on s.game=g.id left join catalog c on c.id=s.civ
      where ${games} and g.map is not null group by 1,2,3`;
    result.mapPicks = await cached(version, [sql, args], async () => (await db.query(sql, args)).rows);
  }
  if (ranked && page === 'civs' && f.mode.includes('team_')) {
    // One row per side before expanding at most four distinct civilizations.
    const values = detail ? [...args, detail] : args;
    const sql = `with sides as (
      select g.id,s.team,g.size/2 as side_size,${bucket} bucket,bool_or(s.won) won,
        array_agg(distinct ${civ}) members
      from game g join seat s on s.game=g.id left join catalog c on c.id=s.civ
      where ${games} and s.team is not null and g.size in (4,6,8) group by 1,2,3,4)
      select a as name,b as partner,side_size as size,bucket,count(*)::int teams,
        count(*) filter(where won)::int wins
      from sides cross join lateral unnest(members) a cross join lateral unnest(members) b
      where a collate "C" <= b ${detail ? `and (a=b or a=$${values.length} or b=$${values.length})` : ''}
      group by 1,2,3,4`;
    result.teams = await cached(version, [sql, values], async () => (await db.query(sql, values)).rows);
  }
  if (ranked && page === 'civs' && !detail) {
    // A 100-point cell can only be reused when no boundary cuts through it.
    const summarized =
      fast &&
      [f.min, f.max, ...f.cuts].every((x) => x === null || x % 100 === 0) &&
      (await db.query("select to_regclass('matchup_stats') as ready")).rows[0].ready;
    const from = summarized
      ? 'matchup_stats g'
      : 'game g join seat s on s.game=g.id join seat o on o.game=g.id and s.team<>o.team';
    const left = summarized ? 'g.civ' : 's.civ';
    const right = summarized ? 'g.opponent' : 'o.civ';
    const pairSQL = `select coalesce(c.slug,'unknown-'||${left}) name,
      coalesce(b.slug,'unknown-'||${right}) opponent, ${bucket} bucket,
      ${
        summarized
          ? 'sum(pairs)::int pairs,sum(wins)::int wins'
          : 'count(*)::int pairs,count(*) filter(where s.won)::int wins'
      }
      from ${from} left join catalog c on c.id=${left} left join catalog b on b.id=${right}
      where ${where} ${fast && !summarized ? 'and size>1 and seconds between 300 and 10800' : ''}
      group by 1,2,3`;
    result.pairs = await cached(version, [pairSQL, args], async () => (await db.query(pairSQL, args)).rows);
  }
  const filter = detail ? 'where ' + fields[page] + '=' + bind(detail) : '';
  const dims = detail
    ? [
        'civs',
        'maps',
        ...(slug ? ['players'] : ['duration']),
        ...(page === 'civs' ? ['opponent'] : []),
      ].filter((d) => d !== page)
    : ranked && page === 'civs'
      ? ['civs', 'maps']
      : page === 'overview'
        ? ['civs', 'maps', ...(slug ? ['players'] : [])]
        : page === 'insights'
          ? ['civs']
          : [page];
  if (page === 'insights') result.trends = await insightRows(db, version, f, recent);
  const releases = recent.slice(0, 2);
  async function rankTable() {
    const rows = result.rows.civs;
    if (!ranked || !rows || page === 'insights') return;
    const prior =
      releases.length === 2
        ? await insightRows(db, version, { ...f, map: page === 'maps' ? detail : f.map }, releases)
        : [];
    rankRows(rows, prior, releases);
  }
  if (fast) {
    const sql = `with grouped as (
    select kind,case when kind='civs' then coalesce(c.slug,'unknown-'||g.name) else g.name end name,
    ${bucket} bucket,sum(games)::int games,sum(picks)::int picks,sum(wins)::int wins,
    sum(duration_sum)/nullif(sum(picks),0) as mean
    from elo_stats g left join catalog c on g.kind='civs' and c.id=g.name
    where ${where} group by 1,2,3)
    select *,100.0*wins::float8/nullif(picks,0) rate,
    case when kind='maps' then 100.0*games::float8/nullif(sum(games) over(partition by kind,bucket),0)
    else 100.0*picks::float8/nullif(sum(picks) over(partition by kind,bucket),0) end share
    from grouped order by kind,bucket,rate desc,name`;
    const records = await cached(version, [sql, args], async () => (await db.query(sql, args)).rows);
    for (const row of records) {
      if (row.kind === 'maps') result.matches += row.games;
      if (dims.includes(row.kind)) (result.rows[row.kind] ??= []).push(row);
    }
    await rankTable();
    return result;
  }
  const groups = dims.map(
    (d) =>
      `select '${d}' kind,${fields[d]} name,bucket,count(distinct game)::int games,count(*)::int picks,count(*) filter(where won)::int wins,avg(seconds) as mean from selected ${d === 'opponent' ? "join lateral (select coalesce(b.slug,'unknown-'||a.civ) opponent from seat a left join catalog b on b.id=a.civ where a.game=selected.game and a.team<>selected.team) opponents on true" : ''} where ${fields[d]} is not null group by 2,3`,
  );
  const sql = `with base as (select s.game,g.map,g.seconds,g.patch,s.won,s.team,s.participant,${civ} civ,${bucket} bucket
 from game g join seat s on s.game=g.id left join catalog c on c.id=s.civ where ${where}),
 selected as (select * from base ${filter}),
 summary as (${groups.join(' union all ')} union all select 'total','all',0,count(distinct game)::int,0,0,avg(seconds) from selected)
 select *,100.0*wins::float8/nullif(picks,0) rate,
 case when kind='maps' then 100.0*games::float8/nullif(sum(games) over(partition by kind,bucket),0)
 else 100.0*picks::float8/nullif(sum(picks) over(partition by kind,bucket),0) end share
 from summary order by bucket,rate desc,name`;
  const records = await cached(version, [sql, args], async () => (await db.query(sql, args)).rows);
  let mean = 0;
  for (const row of records) {
    if (row.kind === 'total') {
      result.matches = row.games;
      mean = row.mean;
    } else (result.rows[row.kind] ??= []).push(row);
  }
  await rankTable();
  if (ranked && detail && result.matches) {
    if (page === 'maps' && mapTotal) {
      result.detailStats = {
        kind: 'maps',
        games: result.matches,
        total: mapTotal,
        share: (100 * result.matches) / mapTotal,
      };
    } else if (page === 'civs') {
      const data = await insightRows(
        db,
        version,
        { ...f, cuts: result.eloBands },
        f.patch === 'all' ? [...patches, 'Unassigned'] : recent,
      );
      const profile = civProfile(data, detail, f.patch || 'all', recent, mean, f.cuts.length > 0);
      if (profile) {
        result.detailStats = profile.detailStats;
        result.rows.patches = profile.patches;
        result.rows.rating = profile.rating;
      }
    }
  }
  return result;
}
