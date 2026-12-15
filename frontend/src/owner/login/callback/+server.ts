import { error, redirect } from '@sveltejs/kit';
import { cookie, origin, owner, startSession } from '../../../lib/server/admin';
import { verifySteam } from '../../../lib/server/steam';

export async function GET({ cookies, url }) {
  const state = cookies.get('aoe_login');
  cookies.delete('aoe_login', { ...cookie, path: '/login' });
  if (!state) error(403);
  const nonce = await verifySteam(url, state, origin, owner).catch(() =>
    error(502, 'Steam verification failed'),
  );
  if (!nonce) error(403);
  const session = await startSession(nonce);
  cookies.set('aoe_session', session, { ...cookie, path: '/admin', maxAge: 86400 });
  redirect(303, '/admin/patches');
}
