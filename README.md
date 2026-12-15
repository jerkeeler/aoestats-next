# AoE Stats

SvelteKit renders ranked and tournament statistics directly from PostgreSQL. Python and SQLAlchemy Core own schema creation, historical import and Relic ingestion. The browser never connects to the database. See [the Redux audit and migration guide](MIGRATION.md).

For Redux migration, restore the PostgreSQL dump first. Then run `uv run python -m scripts.migration.archive_dumps` from `backend/` to retain the original historical Parquets in private storage with a verified inventory. Use the PostgreSQL restore for historical rows. Merge newer ranked games with the carryover tool after import.

## Backend map

Run Python commands from `backend/` with `uv run python -m <module>`. Start in [aoestats/workers](backend/aoestats/workers) to follow a running service.

| Directory under `backend/` | Responsibility |
| --- | --- |
| `aoestats/workers/` | The ladder collector polls profiles. The lobby poller hands missing IDs to Celery tasks in `jobs.py`. |
| `aoestats/integrations/` | `relic/` handles the provider contract, community API requests and lobby snapshots. `news.py` reads the official patch feed. |
| `aoestats/matches/` | `catalog.py` reads dated IDs and labels from `data/`. `parsing.py` validates a match and builds game and seat rows. `ingest.py` stores accepted and held payloads. |
| `aoestats/db/` | `models.py` defines SQLAlchemy tables. `schema.py` initializes and upgrades the database. `summary.py` maintains statistics alongside the SQL files. |
| `aoestats/exports/` | Local snapshots, weekly publication and Parquet import and export. |
| `scripts/` | One-time setup, Redux migration and benchmarks live in `setup/`, `migration/` and `benchmarks/`. Manual history, patch and API checks live directly under `scripts/`. |

Both collection paths call `matches.ingest`. It uses [patch assignment](backend/aoestats/patches.py) and queues each new game for `db.summary.refresh` in the same transaction. The two launchers at the backend root keep existing macOS launchd jobs working.

Python tests live in `backend/tests/`, frontend tests in `frontend/tests/` and the offline Compose suite and shared fixtures in `tests/live/`. See [verification](#verification).

## Exploring ranked statistics

Search for maps and civilizations from the header. Ranked links carry the active filters, including the effective patch. Compare rank, pick rate, win rate and game length on civilization pages. Insights animates pick rate against win rate over up to six releases ending with the selected patch. Select a crest to trace a civilization. The footer shows database-wide counts and the statistics refresh time, cached for one minute.

See [patch discovery and game mod matching](PATCHES.md) for release announcements, official links, timing and corrections.

## Credits

Age of Empires II: Definitive Edition and the game artwork are © Microsoft Corporation. aoestats uses game assets under the [Microsoft Game Content Usage Rules](https://www.xbox.com/en-us/developers/rules). Microsoft does not endorse this project. Ranked match data comes from Relic. Patch notes link to the official Age of Empires site.

## Pages to revisit

These pages are hidden from navigation and still work by direct URL. Hiding a link does not restrict access.

| Page | Route | When revisiting |
| --- | --- | --- |
| Tournaments | `/tournaments` and event subpages | Check imported events, stages, drafts and results before restoring the header tab. |
| Data & API | `/api-info` | Decide which queries and response fields to publish before restoring the footer link. The public API has no backward compatibility requirement. Keep the FAQ and API copy focused on the current site. |

Patch preview (`/preview`) was removed and returns 404. Reintroducing it would require a new decision about displaying unpublished patches.

## Run locally

Use Node 22.22, uv, Docker Compose and the PostgreSQL client tools. Compose publishes PostgreSQL and the cache on loopback. The included password is for local development.

```sh
docker compose up -d postgres redis
export DATABASE_URL=postgresql://postgres:local_dev@127.0.0.1:55438/aoe
export REDIS_URL=''  # Set a Redis URL to enable the optional cache.
# Once, after PostgreSQL accepts connections
psql "$DATABASE_URL" -c 'create database aoe_demo'
psql "$DATABASE_URL" -c 'create database aoe_test'
(cd backend && DATABASE_URL="${DATABASE_URL}_demo" uv run python -m scripts.setup.demo)
cd frontend
npm ci
DATABASE_URL="${DATABASE_URL}_demo" npm run dev -- --port 5274
```

The demo contains generated matches and a fictional tournament. The sample data label follows the database suffix. Try [a custom Elo range](http://localhost:5274/?min=1000&max=1300), [patch comparisons](http://localhost:5274/insights) or [the tournament](http://localhost:5274/tournaments/cup). The server uses the latest published patch by default. Select all patches for records with a missing patch. Elo uses the pregame match average and intervals (low, high]. Use a preset or enter one range. Insights compares up to six published patches. Maps count distinct games. Civilization shares use player selections. Opponent rows pair players on different teams.

## Match provider

The website, demo, database restore, exports and tests work without a live provider. Set `AOE_DEV_HOST` in the ignored `frontend/.env.local` to allow one additional Vite hostname.

Live collection and optional recovery use a trusted external Python module named `aoestats_provider`. Install it from a trusted local source after syncing dependencies. Verify with `cd backend && .venv/bin/python -m aoestats.integrations.relic.provider`. Never install a similarly named dependency from an untrusted index.

The [adapter](backend/aoestats/integrations/relic/provider.py) checks for API version 1. The [offline fixture](tests/live/aoestats_provider.py) illustrates the interface with synthetic data. Keep deployment code outside this repository and mount it read-only into the workers. Missing providers stop collection before processing records.

## Ranked collection

Run in backend against the local aoe database. Use a separate empty database for migration.

```sh
uv run python -m aoestats.db.schema
uv run python -m aoestats.workers.collector --once
uv run python -m scripts.history --retry
```

The macOS installation on this workstation already runs under launchd. For another Mac, run `uv run python -m scripts.setup.install_collector` once to install the 15-minute collector, and `uv run python -m scripts.setup.install_collector --weekly` for the previous completed UTC week's Parquet export on Sundays at 06:15 local time. Both jobs run at login and require the local Compose PostgreSQL service. They write logs under ~/Library/Logs. The installer refuses to overwrite a plist. To stop a job, boot it out and move the plist outside LaunchAgents to prevent automatic loading at the next login.

```sh
launchctl print "gui/$(id -u)/io.aoestats.next.collect"
tail ~/Library/Logs/io.aoestats.next.collect.log
# Substitute weekly for collect to stop the export job.
launchctl bootout "gui/$(id -u)/io.aoestats.next.collect"
mv ~/Library/LaunchAgents/io.aoestats.next.collect.plist ~/Library/Logs/
```

The collector follows AoM Stats' profile discovery, changed-profile checks, recent histories and cache refresh sequence. It polls ladders 3, 4, 13, 14, 1, 2, 15 and 16. Each pass checks the first 200 profiles and advances a saved page per ladder. PAGES_PER_LADDER changes the advance. Only changed or stale profiles need history. Requests group five profiles with up to four in flight. The advisory lock prevents concurrent collectors. At the default limit a full sweep of 45,000 profiles can take about 56 hours. Busy players may have more games than the recent-history window. This is a rolling sample. Increase coverage after measuring cycle time, API limits and disk growth.

Only supported AUTOMATCH types in `backend/aoestats/matches/data/relic_match_types.toml` enter the live pipeline. Custom games and Return of Rome are skipped. Unsupported types previously held in inbox may still be present from earlier experiments. Incomplete ranked games stay in inbox with a problem. Replay info stays in the original payload. No replay files are downloaded or parsed. Game mod IDs take precedence over the release calendar. See [patch operations](PATCHES.md).

### Relic and statistics endpoints

The original [AoE Stats FAQ](https://aoestats.io/faq/) points to [LibreMatch's WorldsEdgeLink reference](https://librematch.github.io/wiki/rlink/index.html). Use `https://aoe-api.worldsedgelink.com` with `title=age2`. The collector uses the same community leaderboard paths as Athens. Run `uv run python -m scripts.verify_relic` in backend for a read-only live check.

Set both DATABASE_URL and REDIS_URL for local web builds and development. Leave REDIS_URL empty to disable caching or use redis://127.0.0.1:56382. The unlisted `/api/stats` endpoint accepts `mode`, `patch`, `map`, `mirrors`, `min`, `max` and `cuts`. It returns match counts, applied filters and rows by civilization and map. See [performance measurements](PERFORMANCE.md) and [migration and backup procedures](MIGRATION.md).

## Ranked collection in Docker

Run from this repository root. Set `PROVIDER_COMPOSE` to the path of your external worker overlay. The offline integration test below runs independently.

1. Set separate `POSTGRES_PASSWORD` and `WEB_DB_PASSWORD` values in the private Compose environment before initialization. Generate each with `openssl rand -hex 32`. Live Compose requires both. The init service provisions `aoestats_web` with read-only transactions by default. Explicit writes are limited to users, sessions, patch review requests and changelog entries. See [private administration](PATCHES.md) for the Steam owner, site origin and Discord webhook settings. The web password must contain at least 24 URL-safe characters. Changing the variable alone cannot rotate an existing database password. Published ports bind to loopback. The defaults are 55438 for PostgreSQL, 56382 for the dashboard cache and 5375 for the web server. Override `PG_PORT`, `CACHE_PORT` or `WEB_PORT` to avoid existing listeners.
2. Supply the match provider to the lobby, priority and maintenance processes through the overlay.
3. Set `AGE2_APP_BINARY_CHECKSUM` and `AGE2_DATA_CHECKSUM` for the current Age II build when available. The defaults of -1 are placeholders.
4. Use a single Beat scheduler. Stop any standalone collector or launchd collection job targeting the same database at cutover. Keep the Mac weekly job only if you also need its private local copies. Follow [the migration guide](MIGRATION.md) before starting collection on a restored database.

```sh
age2_stack() {
  docker compose -f compose.yaml -f compose.live.yaml -f "${PROVIDER_COMPOSE:?Set PROVIDER_COMPOSE}" --profile live "$@"
}
age2_stack build init web
age2_stack up -d --no-build
age2_stack ps
age2_stack logs --tail 50 lobby priority maintenance beat
```

### Serve through server-caddy

For the server deployment, create the shared network first and use this
definition of `age2_stack` in place of the local one above. Use it on every
subsequent deployment so Compose retains the network and origin settings.

```sh
docker network inspect aoestats-proxy >/dev/null 2>&1 || docker network create aoestats-proxy
age2_stack() {
  docker compose -f compose.yaml -f compose.live.yaml -f "${PROVIDER_COMPOSE:?Set PROVIDER_COMPOSE}" -f compose.caddy.yaml --profile live "$@"
}
age2_stack build init web
age2_stack up -d --no-build
```

The override removes the host web port and sets SvelteKit's `ORIGIN` to
`https://aoestats.io`. Only web joins the external network as `aoestats-web:3000`.
PostgreSQL and the cache retain their loopback bindings. Caddy handles TLS,
the www redirect and all web traffic. Follow the
[server-caddy rollout instructions](https://github.com/jerkeeler/server-caddy#connect-aoe-stats)
to attach the proxy and verify both sites. Its `/api/healthcheck` probe checks
that PostgreSQL can read the statistics state. Check collection freshness
separately with the queries below.

For local development or Tailscale, omit `compose.caddy.yaml` to keep the
loopback web port and local origin behavior.

### Weekly Parquet downloads

Open **Weekly backups** in the footer or visit `/backups`. Celery Beat queues
`jobs.weekly` on the maintenance worker every Sunday at 06:15 UTC. The export
covers the previous Sunday at 00:00 UTC through the following Saturday, using
match start time. Both files share one repeatable-read PostgreSQL snapshot.
The exporter checks each file and publishes the directory in one rename.
A database advisory lock prevents concurrent runs. A repeat run checks the
existing manifest and leaves completed files unchanged. Failures retry three
times at 15-minute intervals.

Only the maintenance worker writes the persistent `weekly` Docker volume.
The web service reads it at `/exports`. Preserve this volume when redeploying
and copy it off the host for independent retention. Caddy proxies downloads
through SvelteKit without mounting any backup directory. The application
streams just the two named Parquet files for each completed week. No manual
index update is needed. To populate the last complete week immediately or
recover a missed Sunday during the same week, run the following commands.

```sh
age2_stack exec -T maintenance /app/.venv/bin/python -c 'from aoestats.workers.jobs import weekly; weekly.delay()'
age2_stack logs --tail 30 maintenance
```

For local development, `uv run python -m aoestats.exports.backup --weekly` publishes in `backups/public`
alongside the existing private weekly snapshot. The Mac launch agent uses
06:15 local time. Only the Docker schedule is fixed to 06:15 UTC. Set
`DUMP_DIR` on the web process to change the public directory. Never point it
at the private recovery archive. See [recovery procedures](MIGRATION.md).

### How a game reaches the dashboard

- After each completed poll, the lobby process waits `LOBBY_POLL_SECONDS` (default 5). It requests up to 200 entries per page, including custom games in the pagination count. Only supported ranked AUTOMATCH IDs enter PostgreSQL. Failed, repeated or capped scans preserve the previous snapshot. Tune `LOBBY_PAGE_SIZE` and `LOBBY_MAX_PAGES` (default 100 pages).
- Disappearing IDs become pending in the snapshot transaction. The poller immediately publishes batches of up to ten IDs to the Celery high_priority queue. Two worker processes by default (`MATCH_WORKERS`) request `community/leaderboard/getMatchHistory` with matchIDs. A reappearing lobby cancels pending delivery. Unique game IDs protect against duplicate delivery and sweep races.
- Beat checks for due work every five seconds. A lost message becomes eligible again after a 90-second lease. Missing results retry with delays from five seconds to five minutes, up to nine total attempts. The broker uses its own persistent Redis instance with eviction disabled. The dashboard has a separate disposable Redis cache.
- The maintenance worker reconciles recent histories every 15 minutes, even during lobby outages. A game missed between scans may still fall outside the recent history window. Both paths update the same PostgreSQL summaries and invalidate cached statistics by version. Daily cleanup retains completed and ignored monitor rows for one day and failures for 30 days. Game and replay metadata remain intact.

Check the most recent complete snapshot, retry backlog and latency with the following queries. The lobby health check expects a complete scan within 90 seconds.

```sql
select now()-scanned_at as scan_age, ranked_count from live_scan;
select state, count(*), min(due) as next_due from live_match group by state;
select id, attempts, problem from live_match where state='failed' order by missing_at desc limit 20;
select percentile_cont(0.95) within group (order by stored_at-missing_at) as p95
from live_match where state='done' and stored_at > now()-interval '1 hour';
```

After correcting a failure, reset the affected IDs to `state='pending', attempts=0, due=now(), lease=null` in live_match. Beat will reclaim them.

### Offline integration test

Run `sh tests/live/run.sh` with Docker. Image builds may require registry access. The temporary Compose network blocks outbound traffic. Simulated Relic responses put a ranked match on page two after two custom games, then withhold its first history response. The test checks the retry, eight ladder cursors, a single stored match and the SvelteKit statistics response before removing its temporary stack and volumes.

## Register a civilization

```sql
select s.civ, count(*) from seat s left join catalog c on c.id=s.civ
where c.id is null group by 1 order by 2 desc;
```

After verifying a name, add the exact key and its canonical lowercase slug to `backend/aoestats/matches/data/aliases.json`. A fictional example is `{"redux:999":"example_civ"}`. Run `uv run python -m aoestats.db.schema` from backend against the intended database and reload. The query resolves the original IDs at read time. Multiple IDs may share a slug. An optional frontend/static/civs/example_civ.webp adds the crest on rebuild. For a reassignment of an existing Relic ID, create a new dated configuration before ingestion. Editing a previous era changes the interpretation of all records keyed to that era. Removing an alias from the file does not delete its database row.

## Verification

From the root with the local aoe DATABASE_URL shown above, use the dedicated empty test database. The browser test expects the demo on port 5274 and an installed Chrome.

```sh
(cd backend && DATABASE_URL="${DATABASE_URL}_test" uv run pytest)
(cd frontend && npx vitest run && npm run check && npm run build)
(cd frontend && export CHROME_CHANNEL=chrome DEMO_URL=http://127.0.0.1:5274 DATABASE_URL="${DATABASE_URL}_demo"
 for suite in controls patch-history map-matchup navigation ranked insights
 do node "tests/e2e/$suite.cjs" || exit 1
 done)
```
