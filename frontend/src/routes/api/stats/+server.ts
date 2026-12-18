import { json } from '@sveltejs/kit';
import { report } from '../../../lib/server/stats';
import { legacyQuery, reduxStats } from '../../../lib/legacy';
export async function GET({ url }) {
  const input = url.searchParams;
  const legacy = input.has('grouping') || input.has('elo_range');
  const params = legacy ? legacyQuery(input) : input;
  if (!params) return json({ error: 'Invalid or mixed Elo filters' }, { status: 400 });
  const data = await report('overview', params, legacy ? 'patch' : 'dates');
  const { matches, rows, f, warning } = data;
  if (warning) return json({ error: warning }, { status: 400 });
  return json(legacy ? reduxStats(data, input.get('elo_range') || 'all') : { matches, filters: f, rows });
}
