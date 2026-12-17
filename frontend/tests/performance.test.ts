import pg from 'pg';
import { expect, test, vi } from 'vitest';
import { chartBands, filters } from '../src/lib/filters';
import { epochDay, timeFrames } from '../src/lib/time';
import { rankedReport } from '../src/lib/server/blocks';

// Use one connection so the real reader only sees our temporary tables.
const client = new pg.Client({ connectionString: process.env.PERF_DATABASE_URL });
let listed = 0;
let loaded = 0;
vi.mock('../src/lib/server/db', () => ({
  db: {
    async query(sql: string, values: unknown[]) {
      const result = await client.query(sql, values);
      if (result.fields.some((f) => f.name === 'size')) listed += result.rows.length;
      if (result.fields.some((f) => f.name === 'payload')) loaded += result.rows.length;
      return result;
    },
  },
}));
vi.mock('../src/lib/server/cache', () => ({
  cached: (_version: string, _key: unknown[], load: () => unknown) => load(),
}));

const patches = 73;
const days = patches * 30;
const perDay = 1000;
const end = epochDay('2025-12-31');
const maps = ['arabia', ...Array.from({ length: 11 }, (_, i) => 'map_' + i)];
const civs = ['britons', ...Array.from({ length: 49 }, (_, i) => 'civ_' + i)];

async function seed() {
  await client.query('set search_path = pg_temp');
  await client.query('create temp table catalog as select slug as id, slug from unnest($1::text[]) slug', [
    civs,
  ]);
  await client.query(`
    create temp table patch as select number, true as published from generate_series(1,${patches}) number;
    create temp table blocks (
      id uuid primary key default gen_random_uuid(),
      mode text default 'random_map', patch int, day int, maps text[], civs text[], data bytea
    );
    create index on blocks(mode,patch);
    create index on blocks(mode,day);
    create temp view ranked_block with (security_barrier=true) as
      select * from blocks where patch is null or patch in (select number from patch where published)
  `);
  // Generate raw 1v1 blocks with reproducible ratings, durations and picks.
  let state = 2025;
  const next = (n: number) => ((state = (Math.imul(state, 1664525) + 1013904223) >>> 0) >>> 8) % n;
  const blockSize = perDay * 24;
  for (let patch = 1; patch <= patches; patch++) {
    const data = Buffer.alloc(30 * blockSize);
    for (let i = 0; i < data.length; i += 24) {
      data.writeInt32BE(500 + next(1500), i);
      data.writeDoubleBE(300 + next(4800), i + 4);
      data.writeUInt16BE(next(maps.length), i + 12);
      const first = next(civs.length);
      const second = (first + 1 + next(civs.length - 1)) % civs.length;
      data.set([0, 2, 0, first, 1, 1, 0, second, 2, 0], i + 14);
    }
    await client.query(
      `insert into blocks(patch,day,maps,civs,data)
       select $1,$2::int + i,$3,$4,substring($5::bytea from 1 + i * $6::int for $6)
       from generate_series(0,29) i`,
      [patch, end - days + 1 + (patch - 1) * 30, maps, civs, data, blockSize],
    );
  }
  // 300,000 4v4 games exercise the largest team size and all six pairs per side.
  for (let patch = 64; patch <= 73; patch++) {
    const data = Buffer.alloc(30 * perDay * 48);
    for (let i = 0; i < data.length; i += 48) {
      data.writeInt32BE(500 + next(1500), i);
      data.writeDoubleBE(300 + next(4800), i + 4);
      data.writeUInt16BE(next(maps.length), i + 12);
      data[i + 15] = 8;
      for (let j = 0; j < 8; j++) data.set([0, next(civs.length), 1 + (j % 2), j % 2], i + 16 + j * 4);
    }
    await client.query(
      `insert into blocks(mode,patch,day,maps,civs,data)
       select 'team_random_map',$1,$2::int+i,$3,$4,substring($5::bytea from 1+i*48000 for 48000)
       from generate_series(0,29) i`,
      [patch, end - (74 - patch) * 30 + 1, maps, civs, data],
    );
  }
  await client.query('analyze blocks');
}

async function measure(page: string, detail: string, params: string, expectedGames?: number) {
  const f = filters(new URLSearchParams(params));
  const recent = f.range ? timeFrames(f.range).reverse() : ['73', '72', '71', '70', '69'];
  const selection = { page, detail, f, recent, eloBands: f.cuts.length ? f.cuts : chartBands };
  const times = [];
  let firstRead = 0;
  for (let i = 0; i < 11; i++) {
    listed = loaded = 0;
    const start = performance.now();
    const result = await rankedReport('bench', selection);
    times.push(performance.now() - start);
    expect(result?.matches).toBeGreaterThan(0);
    if (page === 'maps' && !detail) expect(result?.mapPicks.length).toBeGreaterThan(0);
    if (f.mode === 'team_random_map') expect(result?.teams.some((r) => r.name !== r.partner)).toBe(true);
    if (expectedGames) expect(result?.matches).toBe(expectedGames);
    // Verify date pruning and payload reuse independently of host speed.
    if (f.range) expect(listed).toBe(epochDay(f.range.to) - epochDay(f.range.from) + 1);
    if (i === 0) firstRead = loaded;
    else expect(loaded).toBe(0);
  }
  const median = times.slice(4).sort((a, b) => a - b)[3];
  console.log(page, detail, params, 'first ms', times[0].toFixed(1), 'median ms', median.toFixed(1));
  const budget = f.range && listed <= 365 ? 40 : 125;
  expect(median).toBeLessThan(budget * Number(process.env.PERF_BUDGET_SCALE ?? 1));
  return { median, firstRead };
}

test.skipIf(!process.env.PERF_DATABASE_URL)(
  'ranked reports on 2.19 million games',
  async () => {
    await client.connect();
    try {
      const info = await client.query('select current_database() as name');
      expect(info.rows[0].name).toMatch(/_(test|bench)$/);
      await seed();

      await measure('overview', '', 'patch=73', 30000);
      const all = await measure('overview', '', 'patch=all', days * perDay);
      await measure('overview', '', 'patch=all&min=937&max=1567&cuts=1211');
      await measure('civs', 'britons', 'patch=all');
      await measure('maps', 'arabia', 'patch=all');
      await measure('maps', '', 'patch=all', days * perDay);
      await measure('civs', '', 'mode=team_random_map&patch=73', 30000);
      await measure('civs', '', 'mode=team_random_map&patch=all', 300000);
      await measure('civs', 'britons', 'mode=team_random_map&patch=all');
      // Replacing one week of immutable blocks forces a cold read of those days only.
      await client.query('update blocks set id=gen_random_uuid() where day >= $1', [end - 6]);
      const week = await measure('overview', '', 'from=2025-12-25&to=2025-12-31&interval=week', 7 * perDay);
      expect(week.firstRead).toBe(7);
      expect(week.median).toBeLessThan(all.median);
      const year = 'from=2025-01-01&to=2025-12-31';
      await measure('overview', '', year + '&interval=month', 365 * perDay);
      await measure('civs', 'britons', year + '&interval=week');
      await measure('maps', 'arabia', year + '&interval=quarter');
      await measure('insights', '', year + '&interval=week', 365 * perDay);
      await measure('overview', '', 'from=2020-01-03&to=2025-12-31&interval=year', days * perDay);
    } finally {
      await client.end();
    }
  },
  60000,
);
