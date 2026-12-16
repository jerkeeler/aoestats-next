import { redirect, error } from '@sveltejs/kit';
import { report } from '../../lib/server/stats';
import { metadata } from '../../lib/server/metadata';
import { siteData } from '../../lib/server/site';
import { db } from '../../lib/server/db';
import { gameActivity } from '../../lib/server/activity';
export async function load({ params, url }) {
  if (['overview', 'civs'].includes(params.path)) redirect(307, '/' + url.search);
  const site = await siteData();
  const [kind, slug] = params.path.split('/');
  if (slug && kind === 'maps' && url.searchParams.has('map')) {
    const params = new URLSearchParams(url.searchParams);
    params.delete('map');
    redirect(307, url.pathname + (params.size ? '?' + params : ''));
  }
  if (slug && kind === 'maps' && !site.mapOptions.includes(slug)) error(404, 'Map not found');
  if (
    slug &&
    kind === 'civs' &&
    !site.civs.includes(slug) &&
    !(await db.query('select 1 from catalog where slug=$1 limit 1', [slug])).rowCount
  )
    error(404, 'Civilization not found');
  const [result, activity] = await Promise.all([
    report(params.path || 'civs', url.searchParams),
    kind === 'insights' ? gameActivity(db) : null,
  ]);
  return { ...result, activity, site, meta: metadata(result) };
}
