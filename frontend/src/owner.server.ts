import { error, isHttpError, redirect } from '@sveltejs/kit';
import type { Handle } from '@sveltejs/kit/hooks';
import { checkOrigin, origin, requireOwner } from './lib/server/admin';

export { handleError } from './lib/server/errors';

// Caddy replaces this header with its TCP peer. Cloudflare visitors can share
// a peer. Bound both the per-minute request count and memory used by the map.
const attempts = new Map<string, number>();
let windowEnds = 0;
function limitLogin(peer: string) {
  const now = Date.now();
  if (now >= windowEnds) {
    attempts.clear();
    windowEnds = now + 60_000;
  }
  const count = attempts.get(peer) ?? 0;
  if (count >= 30 || (!count && attempts.size >= 4096)) error(429, 'Try again in a minute');
  attempts.set(peer, count + 1);
}

export const handle: Handle = async ({ event, resolve }) => {
  checkOrigin(event.url);
  event.setHeaders({
    'cache-control': 'private, no-store',
    'x-robots-tag': 'noindex, nofollow',
    'referrer-policy': 'same-origin',
  });
  // Authenticate every owner route, including any future additions.
  if (event.route.id === '/login' || event.route.id === '/login/callback') {
    limitLogin(event.request.headers.get('x-owner-peer') ?? 'local');
  } else {
    if (!['GET', 'HEAD'].includes(event.request.method) && event.request.headers.get('origin') !== origin)
      error(403);
    try {
      event.locals.adminId = await requireOwner(event.cookies.get('aoe_session'));
    } catch (cause) {
      if (event.route.id === '/admin' && event.request.method === 'GET' && isHttpError(cause, 403))
        redirect(302, '/login');
      throw cause;
    }
  }
  return resolve(event);
};
