import { lstat, readFile, readdir } from 'node:fs/promises';
import { resolve, join } from 'node:path';

export const directory = resolve(process.env.DUMP_DIR || '../backups/public');
const columns = {
  'matches.parquet': [
    'game_id',
    'leaderboard',
    'patch',
    'started_timestamp',
    'duration',
    'duration_seconds',
    'avg_elo',
    'map',
    'mirror',
    'num_players',
    'replay_enhanced',
  ],
  'players.parquet': ['game_id', 'civ_key', 'civ', 'team', 'winner', 'old_rating'],
};
const names = Object.keys(columns) as (keyof typeof columns)[];

export async function readWeek(week: string) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(week)) return null;
  const date = new Date(week);
  if (date.getUTCDay() !== 0 || date.toISOString().slice(0, 10) !== week) return null;
  const dir = join(directory, week);
  try {
    if (!(await lstat(dir)).isDirectory()) return null;
    const metadata = join(dir, 'manifest.json');
    if (!(await lstat(metadata)).isFile()) return null;
    const manifest = JSON.parse(await readFile(metadata, 'utf8'));
    const files = await Promise.all(
      names.map(async (name) => {
        const stat = await lstat(join(dir, name));
        const { rows, sha256, schema } = manifest[name];
        if (
          !stat.isFile() ||
          !stat.size ||
          !Number.isSafeInteger(rows) ||
          rows < 0 ||
          !/^[a-f0-9]{64}$/.test(sha256) ||
          Object.keys(schema).length !== columns[name].length ||
          !columns[name].every((key) => Object.hasOwn(schema, key))
        )
          throw new Error('Invalid public archive');
        return { name, rows, sha256, size: stat.size };
      }),
    );
    return { week, end: new Date(+date + 6 * 86400000).toISOString().slice(0, 10), files };
  } catch (e) {
    if ((e as NodeJS.ErrnoException).code !== 'ENOENT') console.warn('Unreadable weekly export', week);
    return null;
  }
}

export async function backups() {
  const weeks = await readdir(directory).catch((e) => {
    if (e.code === 'ENOENT') return [];
    throw e;
  });
  const results = await Promise.all(weeks.sort().reverse().map(readWeek));
  return results.filter((w) => w !== null);
}
