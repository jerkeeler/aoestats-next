import { mkdtemp, mkdir, rm, symlink, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterEach, expect, test, vi } from 'vitest';

afterEach(() => {
  vi.unstubAllEnvs();
  vi.resetModules();
});

test('only complete weekly exports with the public columns are eligible', async () => {
  const root = await mkdtemp(join(tmpdir(), 'aoestats-export-'));
  try {
    vi.stubEnv('DUMP_DIR', root);
    const { readWeek, backups } = await import('../src/lib/server/backups');
    const week = '2025-08-31';
    const folder = join(root, week);
    await mkdir(folder);
    const matches = 'matches.parquet';
    const players = 'players.parquet';
    const entry = (columns: string) => ({
      rows: 1,
      sha256: 'a'.repeat(64),
      schema: Object.fromEntries(columns.split(' ').map((column) => [column, 'string'])),
    });
    const manifest = {
      [matches]: entry(
        'game_id leaderboard patch started_timestamp duration duration_seconds avg_elo map mirror num_players replay_enhanced',
      ),
      [players]: entry('game_id civ_key civ team winner old_rating'),
    };
    const meta = join(folder, 'manifest.json');
    const save = () => writeFile(meta, JSON.stringify(manifest));
    await save();
    await writeFile(join(folder, matches), 'sample');
    expect(await backups()).toEqual([]);
    await writeFile(join(folder, players), 'sample');
    expect((await readWeek(week))?.files.map((f) => f.name)).toEqual([matches, players]);
    expect(await readWeek('../' + week)).toBeNull();
    const warning = vi.spyOn(console, 'warn').mockImplementation(() => {});
    try {
      for (const key of ['profile_id', 'future_private_column']) {
        manifest[players].schema[key] = 'int64';
        await save();
        expect(await readWeek(week)).toBeNull();
        delete manifest[players].schema[key];
      }
      await save();
      await rm(join(folder, players));
      await symlink(join(folder, matches), join(folder, players));
      expect(await readWeek(week)).toBeNull();
    } finally {
      warning.mockRestore();
    }
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
