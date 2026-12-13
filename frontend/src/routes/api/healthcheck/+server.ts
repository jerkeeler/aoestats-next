import { json } from '@sveltejs/kit';
import { statsReady } from '../../../lib/server/stats';

export async function GET() {
  const ready = await statsReady().catch(() => false);
  return json(
    { ready },
    {
      status: ready ? 200 : 503,
      headers: { 'cache-control': 'no-store' },
    },
  );
}
