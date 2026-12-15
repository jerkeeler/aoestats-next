# Redux audit and migration

The source is jerkeeler/aoestats-redux main at 4888ad7, dated July 14, 2025. The separate Gatsby project was last pushed in 2023. The Redux checkout contains empty backup and media placeholders.

**The PostgreSQL dump is the source of truth for the migration.** Restore it first and build all historical statistics from that database. Keep the old Parquet exports as a separate, byte-for-byte archive. Never merge them into the migrated games or use them to fill gaps.

## What moves

| Source | Treatment |
| --- | --- |
| Django web models through migration 0037 | Stream all public tables into the restricted legacy schema, including raw records, replay metadata, profiles, auth, drafts, joins and precomputed JSON. Preserve original column values and IDs. |
| web_match and web_matchplayer | Join patch and grouping by Django keys. Use game_id prefixed with r:, interval seconds, average Elo, original team and result, pregame rating, replay summary and Redux civilization key. |
| web_tournament, web_series, tournament matches, participants and stats | Use tournament slug, series name and stage, participant display name, map and t: game IDs. Project stored draft totals. Preserve unmatched series references in the archive. Games without a tournament stay outside ranked results. |
| web_stats, web_elogrouping | Preserve historical snapshots. Recalculate custom groups in frontend/src/lib/server/stats.ts. Reuse Redux's 5–180 minute filter and default 1v1 mirror exclusion. |
| web_rawrelicmatch and player rows | The optional `scripts.migration.recover` command reconstructs unlinked nonduplicate games, including failures due to new civilization IDs. It uses the same normalization as new matches. |
| frontend-nuxt | Port the page families including tournament player details. Redux frontend-svelte only included home and civs. Reuse Redux crests and maps with AoM Stats fonts, colors, themes and server-side pg queries. |
| conf/confs_by_date and web/enums.py | Keep five historical Relic ID maps distinct from the Redux enum. For instance Redux 16 is Goths and the May 2025 Relic 16 is Georgians. |
| web/db_export.py and media | Weekly Parquet pairs contain a subset of ranked fields. They omit tournament history and raw records. Secure a full database backup and separate media copy. |

## Rehearse the import

Use a trusted offline snapshot. Keep the original backup and media intact. The archive is a data copy, without original constraints, sequences, indexes, functions or roles. It contains sensitive data. Keep it private. Estimate storage for the restore, archive, projections, indexes and WAL. A failure rolls back the destination transaction. A large import may need a maintenance window.

1. Restore a PostgreSQL custom dump to an isolated source database. Reuse an isolated restore if it already contains this exact dump. Use a clean destination for each rehearsal. Configure [local PostgreSQL credentials](README.md#local-postgresql-credentials) first. These commands use the password file to keep credentials out of command arguments.

```sh
export PGROOT=postgresql://postgres@127.0.0.1:55438
psql "$PGROOT/postgres" -c 'create database redux_source'
psql "$PGROOT/postgres" -c 'create database aoe_history'
export REDUX_URL="$PGROOT/redux_source"
export DATABASE_URL="$PGROOT/aoe_history"
docker compose exec -T postgres pg_restore -U postgres --no-owner --no-acl --exit-on-error -d redux_source < "$REDUX_DUMP"
```

2. Run the importer. It starts a read-only repeatable-read source transaction, checks COPY counts for each table and reconciles projected game and seat totals before commit. It expects the Redux schema at main and PostgreSQL built-in column types. Older dumps may lack replay fields, profile IDs or patch descriptions and links. Missing replay and profile fields stay null. Recovery skips raw rows that cannot be identified as AUTOMATCH. A previously imported destination is rejected.

```sh
cd backend
uv run python -m scripts.migration.migrate
psql "$DATABASE_URL" -c 'select mode, patch, count(*) from game group by 1,2 order by 1,2'
psql "$DATABASE_URL" -c 'select event, stage, count(*) from game where mode = $$tournament$$ group by 1,2'
psql "$DATABASE_URL" -c 'select count(*) from (select g.id from game g left join seat s on s.game=g.id group by g.id having count(s.id)<>g.size) mismatches'
```

3. Archive the original files after the PostgreSQL migration commits. For older snapshots without a web_dbdump manifest, keep the entire private media tree and reconcile it separately. The verification tool requires that manifest. Set REDUX_MEDIA to the original media directory and PRIVATE_MEDIA_COPY to a dedicated private media root outside Git and the web root. Run from backend. If the historical dumps are stored separately, substitute their original db_dumps directory as the first argument.

```sh
mkdir -p -m 700 "$PRIVATE_MEDIA_COPY"
uv run python -m scripts.migration.archive_dumps "$REDUX_MEDIA/db_dumps" "$PRIVATE_MEDIA_COPY"
psql "$DATABASE_URL" -c 'select count(*) as files, sum(size_bytes) as bytes from legacy.dump_archive'
rsync -a --exclude=/db_dumps/ "$REDUX_MEDIA/" "$PRIVATE_MEDIA_COPY/"
rsync -acni --exclude=/db_dumps/ "$REDUX_MEDIA/" "$PRIVATE_MEDIA_COPY/"
```

The last command should list no differences. Keep the original source intact. Include the private media root in independent backups. PostgreSQL backups contain the inventory and metadata only. The archive files live under `$PRIVATE_MEDIA_COPY/db_dumps/`, separate from newly generated weekly exports.

4. Compare representative patches, Elo boundaries, mirrors and tournament stages against Redux. Stop writers and back up both databases before merging any games gathered by the replacement collector. Use the collector database as a separate read-only source. Allow space for temporary tables, indexes and WAL. Skip carryover if there is no second database.

```sh
export COLLECTED_URL="$PGROOT/aoe"
uv run python -m scripts.patches --discover
uv run python -m scripts.migration.carryover --dry-run
uv run python -m scripts.migration.carryover
```

The rehearsal runs the merge and rolls it back. Review staged, overlapping and inserted counts. Each new ranked match must have exactly its expected number of seats. Overlaps retain historical classification, replay details and seats. The collector inbox is carried forward, including incomplete responses. A second pass with identical data should add zero games. The collector's polling cursors stay with the source.

5. Install the trusted provider as described in [the provider setup](README.md#match-provider) for optional raw recovery. Run `uv run python -m scripts.migration.recover` to attempt unprocessed games and review `select problem,count(*) from inbox group by 1`. Run `uv run python -m scripts.patches --backfill` and verify the results below. Keep original replay details in legacy.

6. Run the live Compose init service or `uv run python -m scripts.setup.bootstrap` with the maintenance connection and distinct private `WEB_DB_PASSWORD` and `WORKER_DB_PASSWORD` values. Use the dedicated `aoestats_web` account for the preview. Verify summary and matchup reads and check that raw payloads, player IDs and the legacy schema remain inaccessible. Switch production only after verifying counts, permissions, latency and mappings. Retain both originals for rollback.

## Historical dump archive

Redux stored paths such as `db_dumps/date_range=2023-04-02_2023-04-08/matches.parquet` in web_dbdump. The migrated legacy.web_dbdump retains dates, original counts, paths and MD5 checksums. The archive command checks those paths and hashes, copies every file under the original db_dumps tree, and verifies each destination with SHA-256. Files absent from the catalog are included, even if their schemas differ. It preserves the original filenames, directory structure, compression and content without decoding any rows.

Missing referenced files, conflicting checksums, symlinks and changed copies fail verification. Correct the source or destination and rerun the same command. It verifies existing files without overwriting them. Completed files remain on disk after an interruption. The legacy.dump_archive inventory commits only after all files pass.

## Separate ranked recovery reference

The table below documents how the standalone recovery utility interprets a pair of exports in a **separate recovery database**. This is outside the PostgreSQL migration. The recovery utility rejects a destination containing legacy.web_match. Archive verification does not depend on this schema.

| Legacy or native column | Destination and handling |
|---|---|
| game_id | Prefix r: and use game.id as the join key. Tournament IDs have a separate prefix. |
| leaderboard or grouping__name, raw_match_type | game.mode uses a supported Age II ranked name or a known numerical fallback. Inspect excluded counts for new modes. |
| started_timestamp, duration, irl_duration | UTC game.started, game.seconds converted from a typed timedelta, optional real seconds in game.source_fields. A native duration_seconds field preserves floating-point precision. Unitless durations require an explicit conversion before import. |
| map, mirror, num_players, avg_elo | game.map, mirror, size and the original fractional Elo. The summary uses ceil only for integer-bound queries. |
| patch or patch__number | game.patch. If the patch is absent from the calendar, the first imported match date is a provisional release date. Supply official dates before ingestion. |
| replay_enhanced, raw_match_type, game_type, game_speed, starting_age, team_0_elo, team_1_elo | game.replay_enhanced and optional game.source_fields. |
| profile_id or raw_profile_id, team, winner, old_rating | seat.profile_id, team, won and rating. Player counts must agree with the match and duplicate non-null profiles fail validation. |
| civ, civ_val, civ_key | Prefer native namespaced keys, then Redux enum IDs, then the exported name. Missing names without an ID use parquet:missing. Names lost by the old exporter cannot be inferred. |
| replay_summary_raw | seat.replay_summary as opaque text. The old exporter converted dictionaries to Python strings. Do not evaluate those strings. |
| new_rating, match_rating_diff, feudal_age_uptime, castle_age_uptime, imperial_age_uptime | Optional seat.source_fields. Native exports round-trip these fields as JSON text. |

The legacy player export included the end timestamp while the match export excluded it. Only player rows with a game in the same pair are imported. Check unpaired_players against excluded modes and the following week's first games. Never discard the original files. Additional unrecognized columns remain in those files. The importer streams 8,192 rows at a time via PostgreSQL COPY, validates player counts, and refreshes the incremental summaries. Check the following after ingestion.

```sql
select count(*) from imported_pair;
select count(*) from pending_game;
select mode, patch, count(*), min(started), max(started) from game group by 1,2 order by 1,2;
select count(*) from seat where replay_summary is not null;
select s.civ, count(*) from seat s left join catalog c on c.id=s.civ where c.id is null group by 1;
```

## Backups and recovery

Run from backend with the local Compose DATABASE_URL from README. By default, local private backups go in a sibling directory named after the checkout with `-backups` appended. For example, `aoestats-next` writes to `../aoestats-next-backups` relative to the project root. An explicit `--directory` overrides the output root for both private snapshots and the public subdirectory. Never serve the private directory. Keep full snapshots, historical files and the local `week-*/ranked` directories private. The local weekly command also creates a separate public pair under `backups/public/YYYY-MM-DD/`. In Docker, the weekly Celery task publishes the same public format to the `weekly` volume. The downloads page at `/backups` lists completed pairs with row counts, sizes and SHA-256 checksums. Join matches and players by `game_id`. These public projections omit player profile IDs, raw replay summaries and source JSON. Use the PostgreSQL backups for complete recovery. A weekly job saves the last complete Sunday-to-Sunday UTC interval using a half-open date range. It skips a completed directory. Use a new export folder to capture late-arriving games. Weekly files are ranked projections and do not contain authentication data or tournament tables. The full backup is on demand.

```sh
uv run python -m aoestats.exports.backup
uv run python -m aoestats.exports.backup --weekly
uv run python -m aoestats.exports.parquets dump "$NEW_PRIVATE_FOLDER" --start 2026-11-29 --end 2026-12-06
```

A full snapshot contains database.dump, database.sha256 and ranked/{matches.parquet,players.parquet,manifest.json}. pg_dump and both Parquets share one repeatable-read snapshot using pg_export_snapshot. Output is renamed into place after completion. A .partial- directory indicates interrupted work. Copy completed backups to protected independent storage before retiring any source. No off-machine replication is configured.

To restore the full database locally, set SNAPSHOT to the absolute completed snapshot path and run from the repository root against a new database. PostgreSQL tools inside Compose match the database version.

```sh
(cd "$SNAPSHOT" && shasum -a 256 -c database.sha256)
docker compose exec -T postgres createdb -U postgres aoe_restore
docker compose exec -T postgres pg_restore -U postgres --exit-on-error -d aoe_restore < "$SNAPSHOT/database.dump"
docker compose exec -T postgres psql -U postgres -d aoe_restore -c 'select count(*) from game'
```

A restored backup may contain pending_game rows captured during collection. Run the collector or rebuild summaries before cutover. For a ranked-only restore, point DATABASE_URL at a different fresh database and run `uv run python -m aoestats.exports.parquets import "$SNAPSHOT/ranked"` in backend. Reconcile by business keys, since new seat IDs are generated. A local snapshot of 30,504 matches and 144,504 seats passed independent PostgreSQL and Parquet restores with matching row counts and aggregate row hashes. Replay metadata, fractional duration and repeated import behavior are covered by the tests.

## Cutover checks

Verify real file schemas and source counts, authoritative patch dates and current civilization mappings. Confirm image and replay media backups separately. Test full query plans on actual history with the read-only web role. The synthetic benchmark is documented in [PERFORMANCE.md](PERFORMANCE.md). Changes to existing match facts require rebuilding summaries. Historical draft management, a continuous Django replication service and a complete DRF breakdown API remain outside this importer.

### Head-to-head charts

For an existing installation, stop the collector during the upgrade and run
`uv run python -m aoestats.db.summary` in `backend` with the new database selected. This
rebuilds both derived tables from stored games and seats. Schedule the rebuild
off peak because it holds a game table share lock. The first collector refresh
also backfills a missing matchup table. Restart the collector with the updated
code before accepting more matches.

One matchup counts one ordered pair of opposing seats. A 1v1 contributes two
observations and a 2v2 contributes eight. The summary stores the upper end
of each 100-point Elo band. Map filters and cutoffs inside a band query the
underlying seats. Civilization IDs resolve through the catalog at query time.

### Verify civilization patch history

Follow [patch operations](PATCHES.md) to review game mod mappings, approximate release times and unassigned matches. Preserve locked historical assignments. Compare filtered pick and win totals against the imported seats for several published patches. Check the all-patch totals separately because these also include unassigned games. Confirm a repeated backfill changes nothing.
