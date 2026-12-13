import { siteData } from '../../lib/server/site';
import { origin } from '../../lib/navigation';

export async function GET() {
  const { maps, civs } = await siteData();
  const paths = [
    '',
    'maps',
    'insights',
    'faq',
    'changelog',
    'backups',
    ...civs.map((c) => 'civs/' + encodeURIComponent(c)),
    ...maps.map((m) => 'maps/' + encodeURIComponent(m)),
  ];
  return new Response(
    '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
      paths.map((path) => '<url><loc>' + origin + '/' + path + '</loc></url>').join('\n') +
      '\n</urlset>',
    { headers: { 'content-type': 'application/xml; charset=utf-8', 'cache-control': 'public, max-age=900' } },
  );
}
