import { error } from '@sveltejs/kit';
import type { Handle } from '@sveltejs/kit/hooks';
import { checkOrigin, origin, requireOwner } from './lib/server/admin';

export const handle: Handle = async ({ event, resolve }) => {
  checkOrigin(event.url);
  event.setHeaders({
    'cache-control': 'private, no-store',
    'x-robots-tag': 'noindex, nofollow',
    'referrer-policy': 'same-origin',
  });
  // Authenticate every owner route, including any future additions.
  if (event.route.id !== '/login' && event.route.id !== '/login/callback') {
    if (!['GET', 'HEAD'].includes(event.request.method) && event.request.headers.get('origin') !== origin)
      error(403);
    event.locals.adminId = await requireOwner(event.cookies.get('aoe_session'));
  }
  return resolve(event);
};
