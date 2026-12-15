# AoE Stats

SvelteKit renders ranked and tournament statistics from published PostgreSQL views. Python and SQLAlchemy Core own schema creation, imports and ingestion. A separate optional owner build handles administration.

Start with [architecture and decisions](docs/ARCHITECTURE.md) to trace a match from discovery to the dashboard. [AGENTS.md](AGENTS.md) maps common changes to their runbooks and tests.

## Production

See the [security and architecture review](docs/REVIEW.md), [operator rollout guide](docs/ROLLOUT.md), [agent runbook](docs/AGENT-ROLLOUT.md) and [architecture diagram](docs/architecture.svg). These cover the single-server Compose installation, one shared Relic token worker and the cold start without historical imports. Keep the [Redux migration guide](MIGRATION.md) for a later release.

[GitHub Actions](.github/workflows/images.yml) builds and tests the AoE web, owner and data images on every branch push. Only main pushes publish the tested set to GHCR. Each tag is `sha-<full commit SHA>`. Deployment is separate. The server pulls the approved release and mounts the private provider at runtime. AoMStats keeps its own `deploy.sh`. The shared token service has its own independent release.

## Backend map

Run Python commands from `backend/` with `uv run python -m <module>`. Start in [aoestats/workers](backend/aoestats/workers) to follow a running service.

| Directory under `backend/` | Responsibility |
| --- | --- |
| `aoestats/workers/` | The ladder collector polls profiles. The lobby poller hands missing IDs to Celery tasks in `jobs.py`. |
| `aoestats/integrations/` | `relic/` handles the provider contract, community API requests and lobby snapshots. `news.py` reads the official patch feed. |
| `aoestats/matches/` | `catalog.py` reads dated IDs and labels from `data/`. `parsing.py` validates a match and builds game and seat rows. `ingest.py` stores normalized matches and minimal retry metadata. |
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

To **watch real lobbies on the development Mac**, follow the [local lobby runbook](docs/LOCAL-LIVE.md). It uses `aoe_lobby`. The commands below set up the separate demo, and the standard Compose stack defaults to `aoe`.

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

The demo contains generated matches and a fictional tournament. The sample data label follows the database suffix. Try [a custom Elo range](http://localhost:5274/?min=1000&max=1300), [patch comparisons](http://localhost:5274/insights) or [the tournament](http://localhost:5274/tournaments/cup). The server uses the latest published patch by default. Select all patches for records with a missing patch. Elo uses the pregame match average and intervals (low, high]. Use a preset or enter one range. Insights and civilization history compare up to five published patches. Insights starts at 20 games per civilization. Choose Any to include smaller samples. Maps count distinct games. Civilization shares use player selections. Opponent rows pair players on different teams.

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

Only supported AUTOMATCH types in `backend/aoestats/matches/data/relic_match_types.toml` enter the live pipeline. Custom games and Return of Rome are skipped. Unsupported types previously held in inbox may still be present from earlier experiments. Incomplete ranked games retain an ID and a safe problem summary. The retry command requests fresh data by ID. New inbox rows keep at most the validated build ID in the payload column. No replay files are downloaded or parsed. Game mod IDs take precedence over the release calendar. See [patch operations](PATCHES.md).

### Relic and statistics endpoints

The original [AoE Stats FAQ](https://aoestats.io/faq/) points to [LibreMatch's WorldsEdgeLink reference](https://librematch.github.io/wiki/rlink/index.html). Use `https://aoe-api.worldsedgelink.com` with `title=age2`. The collector uses the same community leaderboard paths as Athens. Run `uv run python -m scripts.verify_relic` in backend for a read-only live check.

Set both DATABASE_URL and REDIS_URL for local web builds and development. Leave REDIS_URL empty to disable caching or use redis://127.0.0.1:56382. The unlisted `/api/stats` endpoint accepts `mode`, `patch`, `map`, `mirrors`, `min`, `max` and `cuts`. It returns match counts, applied filters and rows by civilization and map. See [performance measurements](PERFORMANCE.md) and [migration and backup procedures](MIGRATION.md).

The Civilizations homepage polls `/api/match-count` every five seconds while visible. The total includes all stored matches and is independent of the filtered results. Give the collector, priority worker and maintenance worker the same `REDIS_URL` as the public web service. After committed batches they publish the absolute PostgreSQL `stats_state.game_count` to `aoe:match-count:<database>`. Every 15-minute sweep republishes it even if no games arrive. The key expires after 15 minutes. On a miss or outage the endpoint reads the same single database row, sharing results for one second.

## Ranked collection in Docker

Run from this repository root. Set `PROVIDER_COMPOSE` to the path of your external worker overlay. The offline integration test below runs independently.

1. Generate distinct URL-safe `POSTGRES_PASSWORD`, `WEB_DB_PASSWORD` and `WORKER_DB_PASSWORD` values with `openssl rand -hex 32`. Use the ignored local environment file. The optional [owner interface](PATCHES.md) requires its own credentials. Bootstrap provisions the roles. Changing the environment alone cannot rotate an existing PostgreSQL owner password.
2. Supply the private provider overlay to the workers and verify the shared worker is publishing the Age II volume. Set `AGE2_APP_BINARY_CHECKSUM` and `AGE2_DATA_CHECKSUM` for the current build. The defaults of -1 are placeholders.
3. Keep one Beat scheduler and stop standalone jobs targeting the same database.

For a local live stack, PostgreSQL, Redis and the public web service bind to loopback. Run only with authorized live credentials.

```sh
age2_stack() {
  docker compose -f compose.yaml -f compose.live.yaml -f "${PROVIDER_COMPOSE:?Set PROVIDER_COMPOSE}" --profile live "$@"
}
age2_stack build init web
age2_stack up -d --no-build
age2_stack ps
```

### Serve through server-caddy

Use the [agent runbook](docs/AGENT-ROLLOUT.md) for the server. The production wrapper adds the private provider overlay and `compose.caddy.yaml`, removing all three host bindings. Web and the optional owner container use separate external proxy networks. Caddy routes [administration](PATCHES.md) to the owner container. After following the release setup use `age2_stack() { ops/stack aoe "$@"; }` for the maintenance commands below. The health endpoint reports database readiness. The separate `ops/ready` gate checks ingestion and public results.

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
- The maintenance worker reconciles recent histories every 15 minutes, even during lobby outages. A game missed between scans may still fall outside the recent history window. Both paths update the same PostgreSQL summaries and invalidate cached statistics by version. Daily cleanup retains completed and ignored monitor rows for one day and failures for 30 days. Normalized game rows remain intact.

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
 for suite in controls patch-history map-matchup navigation ranked insights match-count public
 do node "tests/e2e/$suite.cjs" || exit 1
 done)
```
