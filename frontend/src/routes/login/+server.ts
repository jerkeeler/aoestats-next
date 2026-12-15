import { redirect } from '@sveltejs/kit';
import { cookie, origin } from '../../lib/server/admin';
import { steamLogin, token } from '../../lib/server/steam';

export function GET({ cookies }) {
  const state = token();
  cookies.set('aoe_login', state, { ...cookie, path: '/login', maxAge: 600 });
  redirect(302, steamLogin(origin, state), { external: ['https://steamcommunity.com'] });
}
