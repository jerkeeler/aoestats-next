import type { Client, Pool } from 'pg';
import type { filters } from '../filters';
import { curves, type MasteryRow } from '../mastery';
import { defaultDays, matchingPreset } from '../time';
import { cached } from './cache';

const stored = `select name,band,games,wins,players,margin,gap_margin,classified,classified_players,specialists
  from mastery_summary
  where patch is not distinct from $1::int and first_day is not distinct from $2::date
    and last_day is not distinct from $3::date and ($4::text is null or name=$4)`;
const exact = 'select * from published.mastery($1,$2,$3,$4,$5,$6,$7,$8)';

export async function masteryReport(
  db: Pool | Client,
  f: ReturnType<typeof filters>,
  detail: string,
  latest: string | undefined,
  updated: string,
) {
  const patch = f.range || f.patch === 'all' ? null : Number(f.patch);
  const name = detail || null;
  const from = f.range?.from ?? null;
  const to = f.range?.to ?? null;
  const filter = [f.map || null, f.min, f.max, f.mirrors];
  // The worker stores the latest patch, all patches and the default dates without other filters.
  const common =
    !f.map &&
    !f.mirrors &&
    f.min === null &&
    f.max === null &&
    (f.range ? matchingPreset(f.range) === String(defaultDays) : patch === null || f.patch === latest);
  return cached(updated, ['mastery', name, patch, from, to, ...filter], async () => {
    if (common) {
      const { rows } = await db.query<MasteryRow>(stored, [patch, from, to, name]);
      // Dates the worker has not stored yet use the exact query.
      if (rows.length || !f.range) return curves(rows);
    }
    return curves((await db.query<MasteryRow>(exact, [name, patch, from, to, ...filter])).rows);
  });
}
