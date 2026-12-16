import pg from 'pg';
import { expect, test } from 'vitest';
import { gameActivity } from '../src/lib/server/activity';

test.skipIf(!process.env.DEMO_DATABASE_URL)(
  'activity uses UTC, honors visibility and fills empty bins',
  async () => {
    const db = new pg.Client({ connectionString: process.env.DEMO_DATABASE_URL });
    await db.connect();
    try {
      expect((await db.query('select current_database() name')).rows[0].name).toMatch(/_demo$/);
      await db.query(`set search_path=pg_temp;
      set timezone='America/New_York';
      create temp table game_hour(day date, hour int, patch int, games int, ranked int);
      insert into game_hour values
        ('2026-09-17',1,1,99,99), ('2026-09-18',1,1,4,3),
        ('2026-10-31',0,1,5,5), ('2026-11-01',0,null,3,2),
        ('2026-11-01',0,1,1,1), ('2026-11-01',0,2,99,99),
        ('2026-12-16',23,1,7,6), ('2026-12-17',23,1,9,9);
      create temp table patch(number int, published boolean);
      insert into patch values (1,true),(2,false);
      create temp table event(id text, published boolean, main boolean);
      insert into event values ('cup',true,false),('hidden',false,true);
      create temp table game(mode text, started timestamptz, event text, stage text);
      insert into game values
        ('tournament','2026-12-15 20:00-05','cup','qualifiers'),
        ('tournament','2026-12-15 20:00-05','cup','group'),
        ('tournament','2026-12-15 20:00-05','hidden','qualifiers')`);
      const data = await gameActivity(db, new Date('2026-12-15T23:30-05:00'));
      expect(data.start).toBe('2026-11-01');
      expect(data.today).toBe('2026-12-16');
      expect(data.hours).toEqual([9, 5, ...Array(21).fill(0), 7]);
      expect(data.days).toEqual([3, ...Array(44).fill(0), 6]);
      const later = await gameActivity(db, new Date('2028-12-16'));
      expect(later.start).toBe('2026-12-17');
      expect(later.days).toEqual([9, ...Array(730).fill(0)]);
      expect(later.hours).toEqual(Array(24).fill(0));
      expect((await gameActivity(db, new Date('2032-02-29'))).start).toBe('2030-03-01');
    } finally {
      await db.end();
    }
  },
);
