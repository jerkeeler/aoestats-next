import { db } from './db';
import { cached } from './cache';
import { mapCatalog } from './stats';

type Release = { number: string; released: string; published: boolean; description: string; url: string };
type State = { version: string; blocks?: boolean; game_count?: number; updated_at?: string };
const art = Object.keys(import.meta.glob('/static/maps/*.webp', { query: '?url' })).map((path) =>
  path.split('/').pop()!.slice(0, -5),
);

function official(value: string) {
  try {
    const u = new URL(value);
    if (u.protocol === 'https:' && ['www.ageofempires.com', 'ageofempires.com'].includes(u.hostname))
      return u.href;
  } catch {
    /* Older calendars have no notes URL. */
  }
  return '';
}
async function loadSite() {
  const state: State =
    (
      await db.query(
        "select version,game_count,updated_at,to_jsonb(s)->'ranked_modes' is not null as blocks from stats_state s",
      )
    ).rows[0] ?? {};
  const [calendar, totals, index] = await Promise.all([
    db.query<Release>(`select number::text, released::text, published,
      coalesce(p.description,'') description, coalesce(p.url,'') url
      from patch p where published and released is not null and released <= (now() at time zone 'UTC')::date order by released desc,p.number desc`),
    state.game_count == null
      ? db.query('select count(*) n from game').then((r) => Number(r.rows[0].n))
      : Number(state.game_count),
    cached(state.version, ['site-directory-v1'], async () => {
      const [maps, civs] = await Promise.all([
        mapCatalog(state.version, !!state.blocks),
        db.query<{ name: string }>(`select distinct coalesce(c.slug,'unknown-'||s.name) name
        from (${state.blocks ? 'select distinct unnest(civs) name from ranked_block' : "select distinct name from elo_stats where kind='civs'"}) s left join catalog c on c.id=s.name order by name`),
      ]);
      return { maps, civs: civs.rows.map((r) => r.name) };
    }),
  ]);
  return {
    ...index,
    mapOptions: [...new Set([...art, ...index.maps])].sort(),
    total: totals,
    updated: state.updated_at ? new Date(state.updated_at).toISOString() : null,
    releases: calendar.rows.map((r) => ({ ...r, url: official(r.url) })),
  };
}

// Coalesce concurrent loads, including when Redis is disabled.
let cache: { until: number; value: ReturnType<typeof loadSite> } | undefined;
export function siteData() {
  if (cache && Date.now() < cache.until) return cache.value;
  const value = loadSite();
  cache = { value, until: Date.now() + 60000 };
  value.catch(() => {
    if (cache?.value === value) cache = undefined;
  });
  return value;
}
