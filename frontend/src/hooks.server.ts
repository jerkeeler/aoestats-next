import { error } from '@sveltejs/kit';
import type { Handle } from '@sveltejs/kit/hooks';

export { handleError } from './lib/server/errors';

// Reject unknown HTML and SvelteKit data routes before a database read.
const pages = new Set([
  '',
  'overview',
  'civs',
  'maps',
  'insights',
  'faq',
  'backups',
  'api-info',
  'changelog',
  'tournaments',
]);

export const handle: Handle = async ({ event, resolve }) => {
  if (event.route.id === '/[...path]' && !pages.has(event.params.path?.split('/')[0] ?? ''))
    error(404, 'Page not found');
  if (event.url.href.length > 4096 || /%00/i.test(event.url.href)) error(400, 'Invalid request');
  return resolve(event);
};
