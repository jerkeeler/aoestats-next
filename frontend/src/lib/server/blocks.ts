import { db } from './db';
import { epochDay, type DateRange } from '../time';
import { cached } from './cache';
import { aggregate, type Block, type Selection } from './aggregate';

// UUIDs are immutable. Only reuse buffers still listed by the published view.
// A correction, a new tail or a hidden patch changes that list atomically.
const maxBytes = 128 * 1024 * 1024;
const local = new Map<string, Block>();
let bytes = 0;

async function readBlocks(mode: string, patches: string[] | null, range: DateRange | null) {
  const { rows } = await db.query<{ id: string; size: number; day?: number }>(
    `select id,octet_length(data) as size${range ? ',day' : ''} from ranked_block
     where mode=$1 and ${range ? 'day between $2 and $3' : '($2::int[] is null or patch=any($2))'}
       and (patch is null or patch in (select number from patch where published))`,
    range ? [mode, epochDay(range.from), epochDay(range.to)] : [mode, patches?.map(Number) ?? null],
  );
  // Use the existing SQL path for selections larger than the memory budget.
  if (rows.reduce((sum, row) => sum + row.size, 0) > maxBytes) return null;
  const blocks: Block[] = [];
  const missing = new Map<string, number | undefined>();
  let batchSize = 0;
  const batches: string[][] = [];
  for (const { id, day, size } of rows) {
    const block = local.get(id);
    if (block) {
      local.delete(id);
      local.set(id, block);
      blocks.push(range ? { ...block, day } : block);
      continue;
    }
    if (!batches.length || batchSize + size > 12 * 1024 * 1024) {
      batches.push([]);
      batchSize = 0;
    }
    batches.at(-1)!.push(id);
    batchSize += size;
    missing.set(id, day);
  }
  // Bound temporary base64 strings and avoid retaining them after decoding.
  for (const ids of batches) {
    const result = await db.query<Omit<Block, 'data'> & { id: string; payload: string }>(
      `select id,coalesce(patch::text,'Unassigned') as patch,array_to_json(maps) maps,array_to_json(civs) civs,encode(data,'base64') as payload
       from ranked_block where id=any($1::uuid[])`,
      [ids],
    );
    // A concurrent replacement invalidated the read. Never return a partial report.
    if (result.rows.length !== ids.length) return null;
    for (const { id, patch, maps, civs, payload } of result.rows) {
      const block = local.get(id) ?? { patch, maps, civs, data: Buffer.from(payload, 'base64') };
      if (!local.has(id)) bytes += block.data.length;
      local.set(id, block);
      blocks.push(range ? { ...block, day: missing.get(id) } : block);
      while (bytes > maxBytes) {
        const oldest = local.keys().next().value!;
        bytes -= local.get(oldest)!.data.length;
        local.delete(oldest);
      }
    }
  }
  return blocks;
}

const loading = new Map<string, ReturnType<typeof readBlocks>>();
function sharedBlocks(mode: string, patches: string[] | null, version: string, range: DateRange | null) {
  const key = JSON.stringify([version, mode, patches, range?.from, range?.to]);
  let pending = loading.get(key);
  if (!pending) {
    pending = readBlocks(mode, patches, range).finally(() => loading.delete(key));
    loading.set(key, pending);
  }
  return pending;
}

export function hasBlocks(version: string | undefined, mode: string, range: DateRange) {
  return cached(version, ['ranked-days', mode, range.from, range.to], async () => {
    const { rows } = await db.query<{ found: boolean }>(
      `select exists(select from ranked_block where mode=$1 and day between $2 and $3
         and (patch is null or patch in (select number from patch where published))) as found`,
      [mode, epochDay(range.from), epochDay(range.to)],
    );
    return rows[0].found;
  });
}

export async function rankedReport(version: string, selection: Selection) {
  const { page, detail, f, recent } = selection;
  const patches =
    f.range || f.patch === 'all'
      ? null
      : page === 'insights' || (page === 'civs' && detail)
        ? recent
        : page === 'maps' && !detail
          ? [f.patch]
          : recent.slice(0, 2);
  return cached(version, ['ranked-v3', selection], async () => {
    const [blocks, catalog] = await Promise.all([
      sharedBlocks(f.mode, patches, version, f.range),
      db.query<{ id: string; slug: string }>('select id,slug from catalog'),
    ]);
    if (!blocks) return null;
    return aggregate(blocks, new Map(catalog.rows.map((r) => [r.id, r.slug])), selection);
  });
}
