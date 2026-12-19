# aoestats-next ([aoestats](https://aoestats.io))

aoestats-next is a statistics website (https://aoestats.io) for **Age of Empires II: Definitive Edition**. It turns ranked match results into civilization rankings, head-to-head records and charts of how pick rates and win rates change with each patch.

For example, to see how the Britons fare against the Franks on Arabia, choose the map and read the matchup table. Narrow the results by game mode, patch or date range, and Elo. Copy the URL to share the same filters.

You can [run the demo](#run-locally) and [contribute](#how-to-contribute) using generated matches. You don't need a game account, live credentials or the private match provider.

**What's excluded.** For legal reasons, this repository omits proprietary components used for live session handling and match decoding. We can't supply those components or help you obtain or recreate them. If you want to run live collection, finding or developing a lawful, authorized implementation is up to you.

## Architecture

The web app reads the last published statistics from PostgreSQL. If collection pauses, players can still browse those results.

1. **Discover matches.** A [Python poller](backend/aoestats/workers/lobbies.py) compares complete lobby snapshots. When a ranked game disappears, PostgreSQL records its ID for follow-up. A separate [ladder sweep](backend/aoestats/workers/collector.py) checks recent player histories every 15 minutes to catch missed games. Those histories are limited, so the live data is a rolling sample.
2. **Fetch and validate results.** [Celery workers](backend/aoestats/workers/jobs.py) use a Redis message broker. PostgreSQL tracks pending IDs so a worker can retry if a result is late or a message is lost. Both collection paths use the same [ingestion code](backend/aoestats/matches/ingest.py) to validate teams, assign a patch and store each game once.
3. **Publish statistics.** Python and SQLAlchemy Core write the game, one row per player and a request to refresh statistics in one transaction. A [summary refresh](backend/aoestats/db/summary.py) updates the aggregates, game count and revision together. The revision tells the web app when to refresh cached reports.
4. **Serve pages and downloads.** The SvelteKit [pages](frontend/src/routes) and [stats API](frontend/src/routes/api/stats/+server.ts) share a [report builder](frontend/src/lib/server/stats.ts). In production the public site reads [restricted views](backend/aoestats/db/access.sql) and uses a separate, optional Redis cache. A [separate owner build](frontend/src/owner) handles patch reviews and changelog edits. A weekly job publishes selected ranked data as Parquet files.

See [architecture and decisions](docs/ARCHITECTURE.md) for the match flow, transaction boundaries and counting rules, or the [deployment diagram](docs/architecture.svg) for service and network boundaries.

## Run locally

Use Node.js 22.22 with npm, [uv](https://docs.astral.sh/uv/), Python 3.11 or newer, OpenSSL and Docker Compose. Run the commands below from the repository root in a POSIX shell.

**Start the demo database.** This uses a separate Compose project and volume, with PostgreSQL on `127.0.0.1:55439`. Check `docker compose ls -a` first. Use the project name only for this demo. The password stays in a Git-ignored file. Keep it for as long as you use the volume.

```sh
test -f .env.demo-password || (umask 077 && openssl rand -hex 32 > .env.demo-password)
demo_password=$(cat .env.demo-password)
aoe_demo_compose() {
  PG_PORT=55439 POSTGRES_PASSWORD="${demo_password:?}" \
    docker compose --env-file /dev/null -p aoestats-demo -f compose.yaml "$@"
}
export DATABASE_URL="postgresql://postgres:${demo_password}@127.0.0.1:55439/aoe_demo"
export TEST_DATABASE_URL="postgresql://postgres:${demo_password}@127.0.0.1:55439/aoe_test"
export REDIS_URL=''
aoe_demo_compose up -d postgres
```

**Create the databases and load sample data once per volume.** The [seed script](backend/scripts/setup/demo.py) generates 21,000 ranked matches across nine patches and a fictional tournament with 16 games. Backend tests use a separate, empty database.

```sh
aoe_demo_compose exec -T postgres sh -c 'until pg_isready -q -h 127.0.0.1 -U postgres; do sleep 1; done'
aoe_demo_compose exec -T postgres createdb -U postgres aoe_demo
aoe_demo_compose exec -T postgres createdb -U postgres aoe_test
(cd backend && uv run --frozen python -m scripts.setup.demo)
```

**Start the site** in the same shell. On subsequent visits, repeat the first and third blocks. You only need `npm ci` on first use or when dependencies change.

```sh
(cd frontend && npm ci --ignore-scripts && npm run dev -- --host 127.0.0.1 --port 5274 --strictPort)
```

Open [the demo](http://127.0.0.1:5274/) and look for **Sample data**. Try [an Elo range](http://127.0.0.1:5274/?min=1000&max=1300), [Insights](http://127.0.0.1:5274/insights) or the [Showcase Cup](http://127.0.0.1:5274/tournaments/cup). Stop the site with Ctrl+C. Run `aoe_demo_compose stop` to stop PostgreSQL and keep your data.

If you use a local proxy, set `AOE_DEV_HOST` in the ignored `frontend/.env.local` to allow one additional trusted hostname in Vite. Keep the demo on loopback. It uses the local PostgreSQL administrator account.

After the first setup, `ops/develop` starts PostgreSQL, applies pending migrations to `aoe_demo` and starts the site. It listens on all interfaces for access over a private network such as Tailscale. Use it only on a network you trust. Extra arguments go to Vite. If you start Vite manually after pulling schema changes, run `(cd backend && uv run --frozen alembic upgrade head)` with the demo environment first.

**Develop with real matches.** If you have the [local lobby setup](docs/LOCAL-LIVE.md), stop the demo server and run `ops/develop --live`. It starts the existing `aoestats-next-postgres-1` container and checks read access to `aoe_lobby` on port 55438 before starting Vite. It uses the read-only `aoestats_web` role and `WEB_DB_PASSWORD` from `private/tailnet/.env`. It skips migrations and leaves the collectors stopped if they were off. Put any Vite arguments after `--live`.

### Reading a report

- Reports start on the last 90 days through today in UTC, grouped by week. The bare URL follows today. A ladder with no ranked games in that window starts on its latest published patch. Switch **Filter by** to **By patch** for one release or all patches. Insights then compares up to five patches ending at the selected release. Select a crest to follow a civilization. A civilization needs at least 50 distinct games in a frame to appear.
- Below the civilization chart, **Game activity** shows when games start over the last 90 UTC days and how many ranked games start each day. These charts ignore page filters. Hover, tap or use the arrow keys to inspect counts. A fresh demo places 1,000 games in the 90 days leading up to setup. See examples with synthetic games on [desktop](docs/game-activity.png) and [mobile](docs/game-activity-mobile.png).
- Under **By date**, pick a preset in **Dates (UTC)** or choose **Custom dates…** to set both dates. Last month selects the previous calendar month. Last 30 days includes today. Apply saves the actual dates in the URL, so opening a shared link later keeps the selection. Only the default, Last 90 days by week, stays out of the URL.
- Try [monthly Britons rankings](http://127.0.0.1:5274/civs/britons?from=2025-02-01&to=2025-07-31&interval=month) in the demo or [watch the walkthrough](docs/time-ranges.mp4). Weeks start on the first date. Months, quarters and years follow the calendar. Only the selected days count. Rank changes compare the final two periods.
- Elo uses the average rating before the match. A range of 1000–1300 includes games above 1000 and up to and including 1300. The win rate and pick rate charts share cutoffs at 1000, 1100, 1200, 1400 and 2000. Custom splits override them. Quick Elo keeps its own presets.
- Map share counts games. Pick rate counts player selections. A team game contributes several pairs of opponents to the head-to-head table.
- On [Maps](http://127.0.0.1:5274/maps?patch=all#map-matrix), sort by a map heading and switch between win rate, pick rate and the difference from each civilization’s overall win rate. Hover, tap or use the arrow keys to inspect a cell. The civilization link above the grid opens its results for that map.
- On a [team ladder](http://127.0.0.1:5274/?mode=team_random_map&patch=all#synergies), Team synergies appears below Head-to-head. Choose a team size to compare pairs, or open [a civilization](http://127.0.0.1:5274/civs/britons?mode=team_random_map&patch=all#synergies) to sort teammates and filter small samples.
- Compare [civilization mastery](http://127.0.0.1:5274/insights?patch=all#mastery) or open the [Britons curve](http://127.0.0.1:5274/civs/britons?patch=all#mastery) for ranked 1v1 Random Map. Use a fresh demo seed for these examples. Older demo fixtures lack returning player IDs. See [ROADMAP.md](ROADMAP.md) for future ideas.
- Civilization rankings, map rankings and teammate tables on civilization profiles show the first 10 rows in the current sort order per Elo band. Use **Show all** to expand the table and **Show top 10** to return to the preview.
- The homepage ticker counts all stored games across modes and patches. The rankings count games that meet the current filters and eligibility rules. The [stats API](http://127.0.0.1:5274/api/stats?min=1000&max=1300) accepts `mode`, `patch`, `map`, `mirrors`, `min`, `max` and `cuts`. Without a patch or dates it returns the same default dates as the page and sets `filters.rolling`. Requests in the Redux format (`grouping` or `elo_range`) still default to the latest patch.
- For a [date query](http://127.0.0.1:5274/api/stats?from=2025-01-01&to=2025-03-31&interval=week), replace `patch` with `from` and `to` (inclusive `YYYY-MM-DD`). Set `interval` to `week` (default), `month`, `quarter` or `year`. The API returns combined rows and the latest rank changes. It rejects mixed filters, invalid dates and selections over 520 periods with HTTP 400.

The tournament pages and `/api-info` are accessible by direct URL even though they are absent from the navigation. Treat these routes as public. The API may change as the site evolves.

## How to contribute

1. For bugs, include the affected route, filters, expected result and what you observed. Use the demo to reproduce the issue where possible. For security concerns, follow [the private reporting instructions](SECURITY.md). Keep credentials, session files, real upstream responses and private provider code out of issues, logs and commits.
2. Fork the repository and create a branch for one change. Use [AGENTS.md](AGENTS.md) to find the relevant guide. For example, check the [counting rules](docs/ARCHITECTURE.md#statistics-and-counts) and [benchmarks](PERFORMANCE.md) before changing a ranking query.
3. Add a test or a synthetic fixture that demonstrates the change. Check the page and API together when editing filters. Update the decision guide if data ownership, processing guarantees or public behavior change.
4. Run the [relevant checks](#verification) and open a pull request explaining the change, how you tested it and any checks you skipped. For UI changes, include screenshots from the demo where helpful.

### Verification

After `npm ci --ignore-scripts` in `frontend/`, install the Git hook once per checkout. Run both commands from the repository root.

```sh
uv run --project backend --locked pre-commit install
uv run --project backend --locked pre-commit run --all-files
```

The hook runs Black on staged Python files and Prettier on staged JavaScript, TypeScript and Svelte files. If either formatter changes files, review and stage the edits before retrying the commit. GitHub Actions runs the same hooks on all tracked files and blocks image builds and publication until formatting passes.

Run these commands from the root with the demo environment above. Stop the dev server before building. Python tests require a database ending in `_test`. The frontend checks cover both the public and owner route trees.

```sh
(cd backend && DATABASE_URL="${TEST_DATABASE_URL:?}" uv run pytest)
(cd frontend && DEMO_DATABASE_URL="$DATABASE_URL" npm test && npm run check && npm run build && npm run build:admin)
```

Use a fresh demo seed for date tests. Older fixtures lack match start times. Setting `DEMO_DATABASE_URL` enables the comparison between daily blocks and raw SQL. See the [performance benchmark](PERFORMANCE.md#daily-block-benchmark) for the separate 2.19-million-game test.

For browser tests, start the built site against `aoe_demo` in the same shell.

```sh
(cd frontend && HOST=127.0.0.1 PORT=5274 ORIGIN=http://127.0.0.1:5274 node build/public)
```

In another terminal, repeat the first [demo block](#run-locally) to set the environment. With Chrome installed, run the relevant suites in [frontend/tests/e2e](frontend/tests/e2e). The owner suite uses the test database and simulates sign-in.

```sh
(cd frontend && export CHROME_CHANNEL=chrome DEMO_URL=http://127.0.0.1:5274
 for suite in controls filter-layout patch-history time-range map-matchup matrices navigation ranked insights mastery match-count public
 do node "tests/e2e/$suite.cjs" || exit 1
 done
 DATABASE_URL="${TEST_DATABASE_URL:?}" node tests/e2e/admin.cjs)
```

For worker, SQL grant, queue or image changes, run `sh tests/live/run.sh` from the root. Docker may need registry access to build the images. The suite runs on an isolated network with [synthetic responses](tests/live/aoestats_provider.py) and removes its temporary stack and volumes. It covers retries, duplicate delivery, database permissions, public routes and weekly exports. Live session acceptance and renewal need a separate operational check. For `ops/deploy` changes, run `sh tests/live/deploy.sh`. It needs no Docker and runs in CI.

### Database migrations

Define application tables, constraints and indexes in [SQLAlchemy Core](backend/aoestats/db/models.py). Commit an [Alembic revision](backend/migrations/versions) with each schema change. Keep PostgreSQL views and permissions in [access.sql](backend/aoestats/db/access.sql). The [Redux importer](MIGRATION.md) copies external schemas separately into `legacy`.

Work in `backend/` with `DATABASE_URL` pointing at a disposable development database. Start at the current head, edit the model, then generate a revision.

```sh
uv run python -m aoestats.db.schema
# Edit aoestats/db/models.py here.
uv run alembic revision --autogenerate -m "Describe the schema change"
```

Review the generated upgrade and downgrade. Check renames, constraints, defaults, locks and any data backfill by hand. Keep historical revisions independent of future model changes. Test with representative data, including failure and retry. Use the previous revision ID when testing a downgrade. Revision `0001` protects adopted data by refusing to drop the baseline.

```sh
uv run alembic upgrade head
uv run alembic current --check-heads
uv run alembic check
DATABASE_URL="${TEST_DATABASE_URL:?}" uv run pytest
```

The Alembic CLI changes the schema. The standalone schema command also syncs the civilization catalog and invalidates cached reports. Run it before starting standalone collectors. For a [server release](docs/AGENT-ROLLOUT.md#routine-releases), use `ops/deploy`. The init service also refreshes statistics and provisions views and grants in the same transaction.

### Register a civilization

Check for unmatched IDs in the intended development database.

```sql
select s.civ, count(*) from seat s left join catalog c on c.id=s.civ
where c.id is null group by 1 order by 2 desc;
```

After verifying a name, add the exact key and its canonical lowercase slug to [aliases.json](backend/aoestats/matches/data/aliases.json). A fictional example is `{"redux:999":"example_civ"}`. Run `uv run python -m aoestats.db.schema` from `backend/` against the intended database and reload. Several IDs may share a slug. An optional `frontend/static/civs/example_civ.webp` adds the crest on rebuild. Removing an alias from the file leaves its database row in place.

If Relic reassigns an ID, add a new [dated configuration](backend/aoestats/matches/data/confs_by_date) before ingestion. Editing a previous era changes the interpretation of every record keyed to that era.

## Operating a live installation

The rest of this guide is for operators. Use a separate shell and verify the target database before starting any jobs. Check existing Compose projects and scheduled jobs. Bootstrap modifies schema, grants and **cluster-wide role passwords**. Keep one Beat scheduler per stack and avoid running standalone and scheduled sweeps against the same database.

| Task | Guide |
| --- | --- |
| Watch real lobbies on the development Mac | [Local lobby runbook](docs/LOCAL-LIVE.md) uses `aoe_lobby`. The default Compose database `aoe` holds a separate dataset. |
| Manage patches and the owner site | [Patch discovery and game mod matching](PATCHES.md) |
| Import history, restore data or verify private archives | [Migration and recovery](MIGRATION.md) |
| Deploy a release | [Security review](docs/REVIEW.md), [operator plan](docs/ROLLOUT.md) and [release steps](docs/AGENT-ROLLOUT.md) |

### Match provider

The public [provider interface](backend/aoestats/integrations/relic/provider.py) and [synthetic fixture](tests/live/aoestats_provider.py) are available for development. Support ends at that interface. Please keep proprietary implementations, instructions for reproducing them and requests for access out of issues and pull requests.

Live collection and optional raw recovery require a trusted external Python module named `aoestats_provider` implementing API version 1. If you already have an authorized provider, verify compatibility with `(cd backend && .venv/bin/python -m aoestats.integrations.relic.provider)`. Never install a similarly named dependency from an untrusted index. Keep the implementation outside the repository and application images. Mount it read-only into workers.

The collector accepts [supported ranked match types](backend/aoestats/matches/data/relic_match_types.toml). Ranked Death Match lobbies count toward the same solo and team ladders as historical matchmaking games. The collector skips other custom games, Quick Play and Return of Rome.

It downloads no replay files. New inbox records retain an ID, a sanitized problem summary on failure and at most a validated build ID in the payload. Retry requests fetch fresh data by ID. For a read-only live check, run `uv run python -m scripts.verify_relic` in `backend/`. See [LibreMatch's WorldsEdgeLink reference](https://librematch.github.io/wiki/rlink/index.html) for API background.

### Ranked collection in Docker

For a local live stack, use authorized credentials and run from the repository root. PostgreSQL, Redis and the public web service bind to loopback.

1. Generate distinct URL-safe `POSTGRES_PASSWORD`, `WEB_DB_PASSWORD` and `WORKER_DB_PASSWORD` values with `openssl rand -hex 32`. Store them in an ignored, access-restricted environment file. The optional [owner interface](PATCHES.md) requires its own credentials. Changing the environment alone cannot rotate an existing PostgreSQL owner password.
2. Set `PROVIDER_COMPOSE` to the path of your external worker overlay. Reuse the active session producer and verify it is publishing the Age II volume. Set `AGE2_APP_BINARY_CHECKSUM` and `AGE2_DATA_CHECKSUM` for the current build. The defaults of -1 are placeholders.
3. Check the resolved database targets for init, web and workers using the [filtered configuration check](docs/LOCAL-LIVE.md#choose-the-database-before-starting-anything) with the stack function below. Keep expanded configuration, authenticated URLs and token contents out of logs.

```sh
age2_stack() {
  docker compose -f compose.yaml -f compose.live.yaml -f "${PROVIDER_COMPOSE:?Set PROVIDER_COMPOSE}" --profile live "$@"
}
```

After checking the targets and stopping competing jobs, start the stack.

```sh
age2_stack build init web
age2_stack up -d --no-build
age2_stack ps
```

See [discovery and delivery](docs/ARCHITECTURE.md#discovery-and-delivery) for polling, retry and retention behavior. Use the [monitoring queries](docs/LOCAL-LIVE.md#are-workers-keeping-up) against the chosen database. The health endpoint checks database readiness. The separate `ops/ready` gate checks ingestion and public results.

### Local PostgreSQL credentials

The base Compose project on port 55438 requires `POSTGRES_PASSWORD`. For a new database, generate a unique URL-safe password with `openssl rand -hex 32` and store it in the ignored root `.env` with mode `0600`. The demo above supplies its own password.

**Existing volumes keep their original password.** If you used the old shared development default, stop scheduled clients, confirm the project and rotate the role with `\password postgres` in an authenticated psql session. Update the private Compose configuration and all clients together. Changing the file alone won't rotate a database role. Reinstall old launch agents after removing the old plist from service.

For local Python tools, psql and macOS launch agents, put a matching entry in [`~/.pgpass`](https://www.postgresql.org/docs/17/libpq-pgpass.html) with mode `0600`. Use host `127.0.0.1`, port `55438`, user `postgres` and the target database. Include each database you use for migration. Keep credentials out of command arguments, logs and launch agent files.

### Standalone collection

For local Compose, use the [password file](#local-postgresql-credentials) and a separate empty database for [migration](MIGRATION.md). Run the following from `backend/` with the trusted provider installed and no competing sweeps.

```sh
export DATABASE_URL=postgresql://postgres@127.0.0.1:55438/aoe
uv run python -m aoestats.db.schema
uv run python -m aoestats.workers.collector --once
uv run python -m scripts.history --retry
```

For web development set `REDIS_URL` to an empty string to disable caching or `redis://127.0.0.1:56382` for the default local cache. Give the collector, priority worker, maintenance worker and public web service the same cache URL for [match count updates](docs/ARCHITECTURE.md#statistics-and-counts). Keep the persistent broker separate.

On macOS the [launch agent installer](backend/scripts/setup/install_collector.py) targets the default local Compose credentials. Run `uv run python -m scripts.setup.install_collector` to install the 15-minute collector or add `--weekly` for the Sunday export at 06:15 local time. Both jobs run at login and require the local Compose PostgreSQL service. The installer refuses to overwrite a plist. Check the job before stopping it. Substitute `weekly` for `collect` to manage the export job.

```sh
launchctl list | grep io.aoestats.next.collect
```

To prevent automatic loading at the next login, stop the job and move its plist outside LaunchAgents.

```sh
launchctl bootout "gui/$(id -u)/io.aoestats.next.collect"
mv ~/Library/LaunchAgents/io.aoestats.next.collect.plist ~/Library/Logs/
```

### Production and weekly downloads

[GitHub Actions](.github/workflows/images.yml) builds and tests the web, owner and data images. Successful main pushes publish the tested set to GHCR as `sha-<full commit SHA>`. Deployment is a separate operator action. On the server, `ops/deploy` releases the latest main commit and `ops/deploy <SHA>` releases or rolls back to an earlier one. See [routine releases](docs/AGENT-ROLLOUT.md#routine-releases). The production wrapper adds the private provider overlay and `compose.caddy.yaml`, removing all three host bindings. Caddy routes administration to the owner container.

Celery Beat queues a weekly export on Sundays at 06:15 UTC for the previous Sunday through Saturday by match start time. Both Parquet files share a PostgreSQL snapshot. The maintenance worker publishes them to the persistent `weekly` volume and the website serves them at `/backups`. Preserve the volume across deployments and keep an independent copy. Only expose the public directory through `DUMP_DIR`. Never point it at a [private recovery archive](MIGRATION.md#backups-and-recovery).

To populate the last complete week or recover a missed Sunday during the same week, use the local stack function above or define `age2_stack() { ops/stack aoe "$@"; }` after server setup. Completed exports stay unchanged.

```sh
age2_stack exec -T maintenance /app/.venv/bin/python -c 'from aoestats.workers.jobs import weekly; weekly.delay()'
age2_stack logs --tail 30 maintenance
```

## License and credits

The [ISC license](LICENSE.txt) covers the software. Third-party artwork and data retain their respective rights. Age of Empires II: Definitive Edition and the game artwork are © Microsoft Corporation. aoestats uses game assets under the [Microsoft Game Content Usage Rules](https://www.xbox.com/en-us/developers/rules). Microsoft does not endorse this project. Some map icons were converted from images supplied by [AoE II Companion](https://aoe2companion.com/). Ranked match data comes from Relic. Patch notes link to the official Age of Empires site.
