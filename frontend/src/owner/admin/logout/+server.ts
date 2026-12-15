import { cookie, write } from '../../../lib/server/admin';
import { hash } from '../../../lib/server/steam';

export async function POST({ cookies }) {
  const session = cookies.get('aoe_session')!;
  await write((client) =>
    client.query('update admin_session set expires_at=now() where token_hash=$1', [hash(session)]),
  );
  cookies.delete('aoe_session', { ...cookie, path: '/admin' });
  return new Response('Signed out.', { headers: { 'content-type': 'text/plain; charset=utf-8' } });
}
