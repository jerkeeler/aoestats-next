import type { Handle } from '@sveltejs/kit/hooks';

// Reject unknown HTML and SvelteKit data routes before a database read.
const pages = new Set([
  '', 'overview', 'civs', 'maps', 'insights', 'faq', 'backups', 'api-info', 'changelog', 'tournaments',
]);

export const handle: Handle = async ({ event, resolve }) => {
  if (event.route.id === '/[...path]' && !pages.has(event.params.path?.split('/')[0] ?? ''))
    return new Response('Not found', { status: 404 });
  if (event.url.href.length > 4096 || /%00/i.test(event.url.href))
    return new Response('Invalid request', { status: 400 });
  return resolve(event);
};
