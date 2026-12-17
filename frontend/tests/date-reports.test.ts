import pg from 'pg';
import { expect, test, vi } from 'vitest';
import { report } from '../src/lib/server/stats';
import * as blocks from '../src/lib/server/blocks';

const db = new pg.Client({ connectionString: process.env.DEMO_DATABASE_URL });
vi.mock('$app/env/private', () => ({ DATABASE_URL: process.env.DEMO_DATABASE_URL, REDIS_URL: '' }));
vi.mock('../src/lib/server/db', () => ({
  get db() {
    return db;
  },
}));

test.skipIf(!process.env.DEMO_DATABASE_URL)(
  'daily blocks and raw SQL agree on the seeded demo',
  async () => {
    await db.connect();
    try {
      expect((await db.query('select current_database() name')).rows[0].name).toMatch(/_demo$/);
      await db.query('begin read only');
      await db.query("set local timezone='America/New_York'");
      const reader = vi.spyOn(blocks, 'rankedReport');
      for (const [path, params] of [
        ['overview', 'interval=week&cuts=1100,2000'],
        ['civs', 'interval=quarter&map=arabia&min=937&max=1567&cuts=1211'],
        ['maps', 'interval=year&mode=team_random_map&cuts=1100,1333'],
        ['maps', 'patch=all'],
        ['civs', 'patch=100009&mode=team_random_map'],
        ['civs', 'mode=team_random_map&cuts=1371&map=arabia'],
        ['maps/arena', 'interval=month&mirrors=on'],
        ['civs/britons', 'interval=quarter&mode=team_random_map'],
        ['civs/britons', 'interval=week&cuts=1200,1400&map=arabia'],
        ['insights', 'interval=month&cuts=1200&mirrors=on'],
      ]) {
        const q = new URLSearchParams(
          (params.startsWith('patch=') ? '' : 'from=2025-01-17&to=2025-08-14&') + params,
        );
        const fast = await report(path, q);
        expect(fast.matches).toBeGreaterThan(0);
        expect(await reader.mock.results.at(-1)?.value).toBeTruthy();
        reader.mockResolvedValueOnce(null);
        const sql = await report(path, q);
        expect(sql.matches).toBe(fast.matches);
        expect(sql.detailStats).toEqual(fast.detailStats);
        const ordered = <
          T extends {
            name: string;
            bucket: number;
            patch?: string;
            opponent?: string;
            map?: string;
            partner?: string;
            size?: number;
          },
        >(
          rows: T[],
        ) => {
          const key = (r: T) => [r.bucket, r.name, r.patch, r.opponent, r.map, r.partner, r.size].join('/');
          return rows.slice().sort((a, b) => key(a).localeCompare(key(b)));
        };
        expect(ordered(sql.trends)).toEqual(ordered(fast.trends));
        expect(ordered(sql.teams)).toEqual(ordered(fast.teams));
        expect(ordered(sql.mapPicks)).toEqual(ordered(fast.mapPicks));
        expect(ordered(sql.pairs)).toEqual(ordered(fast.pairs));
        expect(Object.keys(sql.rows).sort()).toEqual(Object.keys(fast.rows).sort());
        for (const [key, rows] of Object.entries(fast.rows)) {
          expect(ordered(sql.rows[key])).toEqual(
            ordered(rows).map((r) => ({
              ...r,
              rate: expect.closeTo(r.rate, 8),
              share: expect.closeTo(r.share, 8),
            })),
          );
        }
      }
    } finally {
      vi.restoreAllMocks();
      await db.end();
    }
  },
  30000,
);
