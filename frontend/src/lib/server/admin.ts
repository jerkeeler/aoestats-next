import { ADMIN_STEAM_ID, SITE_ORIGIN } from '$app/env/private';
import { error } from '@sveltejs/kit';
import type { PoolClient } from 'pg';
import { db } from './db';
import { hash, token } from './steam';

export const owner = ADMIN_STEAM_ID;
export const origin = SITE_ORIGIN.replace(/\/$/, '');
export const cookie = {
  httpOnly: true,
  sameSite: 'lax' as const,
  secure: origin.startsWith('https:'),
};

export function checkOrigin(url: URL) {
  if (
    !/^\d{17}$/.test(owner) ||
    url.origin !== origin ||
    (!cookie.secure && !import.meta.env.DEV && url.hostname !== 'localhost')
  )
    error(404);
}

// The web role defaults to read-only. Only these short transactions opt into writes.
export async function write<T>(fn: (client: PoolClient) => Promise<T>) {
  const client = await db.connect();
  try {
    await client.query('begin read write');
    const result = await fn(client);
    await client.query('commit');
    return result;
  } catch (e) {
    await client.query('rollback');
    throw e;
  } finally {
    client.release();
  }
}

export async function startSession(nonce: string) {
  const session = token();
  return write(async (client) => {
    // Keep consumed Steam nonces through the full replay window, even after logout.
    await client.query("delete from admin_session where expires_at < now()-interval '10 minutes'");
    const result = await client.query(
      `with account as (
        insert into users(steam_id) values($1)
        on conflict(steam_id) do update set last_login=now() returning id
      )
      insert into admin_session(token_hash,user_id,nonce_hash,expires_at)
      select $2,id,$3,now()+interval '1 day' from account
      on conflict(nonce_hash) do nothing`,
      [owner, hash(session), nonce],
    );
    if (!result.rowCount) error(403, 'Expired Steam login');
    return session;
  });
}

export async function requireOwner(session?: string) {
  if (!session || !/^[a-f0-9]{64}$/.test(session)) error(403);
  const result = await db.query(
    `select u.id from admin_session s join users u on u.id=s.user_id
     where s.token_hash=$1 and s.expires_at>now() and u.steam_id=$2`,
    [hash(session), owner],
  );
  if (!result.rowCount) error(403);
  return result.rows[0].id as number;
}
