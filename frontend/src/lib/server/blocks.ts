import { db } from './db';
import { cached } from './cache';
import { aggregate, type Block, type Selection } from './aggregate';

// UUIDs are immutable. Only reuse buffers still listed by the published view.
// A correction, a new tail or a hidden patch changes that list atomically.
const maxBytes = 128 * 1024 * 1024;
const local = new Map<string, Block>();
let bytes = 0;

async function readBlocks(mode: string, patches: string[] | null) {
  const { rows } = await db.query<{ id: string; size: number }>(
    `select id,octet_length(data) as size from ranked_block
     where mode=$1 and ($2::int[] is null or patch=any($2))
       and (patch is null or patch in (select number from patch where published))`,
    [mode, patches?.map(Number) ?? null],
  );
  // Use the existing SQL path for selections larger than the memory budget.
  if (rows.reduce((sum, row) => sum + row.size, 0) > maxBytes) return null;
  const blocks: Block[] = [];
  const missing: string[] = [];
  for (const { id } of rows) {
    const block = local.get(id);
    if (block) {
      local.delete(id);
      local.set(id, block);
      blocks.push(block);
    } else missing.push(id);
  }
  // Bound temporary base64 strings and avoid retaining them after decoding.
  for (let i = 0; i < missing.length; i += 32) {
    const ids = missing.slice(i, i + 32);
    const result = await db.query<Omit<Block, 'data'> & { id: string; payload: string }>(
      `select id,coalesce(patch::text,'Unassigned') as patch,maps,civs,encode(data,'base64') as payload
       from ranked_block where id=any($1::uuid[])`,
      [ids],
    );
    // A concurrent replacement invalidated the read. Never return a partial report.
    if (result.rows.length !== ids.length) return null;
    for (const { id, patch, maps, civs, payload } of result.rows) {
      const block = local.get(id) ?? { patch, maps, civs, data: Buffer.from(payload, 'base64') };
      if (!local.has(id)) bytes += block.data.length;
      local.set(id, block);
      blocks.push(block);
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
function sharedBlocks(mode: string, patches: string[] | null, version: string) {
  const key = JSON.stringify([version, mode, patches]);
  let pending = loading.get(key);
  if (!pending) {
    pending = readBlocks(mode, patches).finally(() => loading.delete(key));
    loading.set(key, pending);
  }
  return pending;
}

export async function rankedReport(version: string, selection: Selection) {
  const { page, detail, f, recent } = selection;
  const patches =
    f.patch === 'all'
      ? null
      : page === 'insights' || (page === 'civs' && detail)
        ? recent
        : page === 'maps' && !detail
          ? [f.patch]
          : recent.slice(0, 2);
  return cached(version, ['ranked-v2', selection], async () => {
    const [blocks, catalog] = await Promise.all([
      sharedBlocks(f.mode, patches, version),
      db.query<{ id: string; slug: string }>('select id,slug from catalog'),
    ]);
    if (!blocks) return null;
    return aggregate(blocks, new Map(catalog.rows.map((r) => [r.id, r.slug])), selection);
  });
}
