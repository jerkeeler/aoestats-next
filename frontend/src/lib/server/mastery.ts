import type { Client, Pool } from 'pg';
import type { filters } from '../filters';
import { curves, type MasteryRow } from '../mastery';
import { cached } from './cache';

export async function masteryReport(
  db: Pool | Client,
  f: ReturnType<typeof filters>,
  detail: string,
  latest: string | undefined,
  updated: string,
) {
  const patch = f.range || f.patch === 'all' ? null : Number(f.patch);
  const common =
    !f.range &&
    !f.map &&
    !f.mirrors &&
    f.min === null &&
    f.max === null &&
    (patch === null || f.patch === latest);
  const sql = common
    ? `select name,band,games,wins,players,margin,gap_margin,classified,classified_players,specialists
       from mastery_summary
       where patch is not distinct from $1::int and ($2::text is null or name=$2)`
    : 'select * from published.mastery($1,$2,$3,$4,$5,$6,$7,$8)';
  const args = common
    ? [patch, detail || null]
    : [
        detail || null,
        patch,
        f.range?.from ?? null,
        f.range?.to ?? null,
        f.map || null,
        f.min,
        f.max,
        f.mirrors,
      ];
  return cached(updated, [sql, args], async () => curves((await db.query<MasteryRow>(sql, args)).rows));
}
