import { DATABASE_URL } from '$app/env/private';
import { json } from '@sveltejs/kit';
import { readCache } from '../../../lib/server/cache';
import { db } from '../../../lib/server/db';

async function loadTotal() {
  const database = decodeURIComponent(new URL(DATABASE_URL).pathname.slice(1));
  const cached = await readCache('aoe:match-count:' + database);
  if (cached && /^\d+$/.test(cached) && Number.isSafeInteger(Number(cached))) return Number(cached);

  const result = await db.query('select game_count from stats_state');
  const total = result.rows[0]?.game_count;
  return total == null ? null : Number(total);
}

// Bound traffic to the singleton row even when Redis is cold or unavailable.
let recent: { until: number; value: ReturnType<typeof loadTotal> } | undefined;
export async function GET() {
  if (!recent || Date.now() >= recent.until) {
    recent = { until: Date.now() + 1000, value: loadTotal() };
  }
  const total = await recent.value.catch(() => null);
  return json({ total }, { status: total == null ? 503 : 200, headers: { 'cache-control': 'no-store' } });
}
