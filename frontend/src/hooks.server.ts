import { error } from '@sveltejs/kit';
import type { Handle } from '@sveltejs/kit/hooks';
import { checkOrigin, origin, requireOwner } from './lib/server/admin';

export const handle: Handle = async ({ event, resolve }) => {
  const paths = [event.route.id ?? '', event.url.pathname];
  const admin = paths.some((path) => /^\/admin(?:\/|$)/.test(path));
  if (admin || paths.some((path) => /^\/login(?:\/|$)/.test(path))) {
    checkOrigin(event.url);
    event.setHeaders({
      'cache-control': 'private, no-store',
      'x-robots-tag': 'noindex, nofollow',
      'referrer-policy': 'same-origin',
      'content-security-policy': "frame-ancestors 'none'",
    });
    if (admin) {
      if (!['GET', 'HEAD'].includes(event.request.method) && event.request.headers.get('origin') !== origin)
        error(403);
      event.locals.adminId = await requireOwner(event.cookies.get('aoe_session'));
    }
  }
  return resolve(event);
};
