# Agent runbook

Use the [operator guide](ROLLOUT.md) for configuration and recovery requirements. Verify the target, authorization, backup restore drill and release inputs first. Run blocks individually in a clean shell. Stop on failure and leave later stages paused. Do not run global cleanup, remove live volumes, print resolved secrets or start extra schedulers. Planning and CI stop before host changes.

## AoE build gate

Pushing a branch starts the [image workflow](../.github/workflows/images.yml). It checks the Compose topology, builds the data, web and private admin images, verifies the public browser bundle and runs the offline Compose suite against those exact images. Manual runs and feature branches only test. Only successful main pushes publish. No app checkout other than aoestats Next is used in CI.

Record the full approved main commit SHA as RELEASE. Check the run and its published digests before deployment. For example, from the corresponding AoE checkout run the following checks.

```sh
set -eu
umask 077
export RELEASE="$(git rev-parse HEAD)"
export STATS_CONFIG=/etc/stats
test -z "$(git status --porcelain)"
gh run list --workflow images.yml --branch main --commit "$RELEASE" --event push
```

Require a successful publishing step for that exact revision. Record all three digests from the summary. The GHCR packages are `ghcr.io/jerkeeler/aoestats-next-data`, `ghcr.io/jerkeeler/aoestats-next-web` and `ghcr.io/jerkeeler/aoestats-next-admin`, each tagged `sha-<full SHA>`. Configure the target with read-only package access. Check the same revision out on the server for its Compose files and scripts. Re-export RELEASE there.

For local CI reproduction use `ops/build`, then `AOE_RELEASE="sha-$(git rev-parse HEAD)" sh tests/live/run.sh --prebuilt`. The default local image names differ from the registry names. These commands require no private provider or live account.

## First install only

On the server, run from the AoE checkout unless otherwise indicated. Confirm the existing AoM project, mounts and certificate volume and that the new project name `aoestats-next-prod` is unused. Keep old service definitions available and check disk capacity. Record current DNS records and rollback targets.

### 1. Caddy

```sh
python3 ops/check_topology.py --siblings
sh tests/live/preflight.sh
sh ../server-caddy/test.sh
ops/preflight
docker volume inspect caddy_data --format '{{.Name}}'
for net in aomstats-proxy aoestats-proxy aoestats-owner-proxy
do
  docker network inspect "$net" >/dev/null 2>&1 || docker network create "$net"
done
test ! -e ../server-caddy/config/active/aoestats.caddy
ops/stack caddy pull caddy
ops/stack caddy run --rm --no-deps caddy caddy validate --config /etc/caddy/Caddyfile
docker inspect -f '{{with index .NetworkSettings.Networks "aomstats-proxy"}}{{.Aliases}}{{end}}' aom-frontend
```

If unattached, connect the existing frontend once with `docker network connect --alias aomstats-web aomstats-proxy aom-frontend`. Stop on conflicting aliases. Probe before changing listeners.

```sh
ops/stack caddy run --rm --no-deps caddy wget -T 10 -qO /dev/null http://aomstats-web:3000/api/healthcheck
```

If the original proxy is still serving, record its restart policy and stop it in the approved window. Prevent it from automatically reclaiming ports. Preserve the external TLS volume. If shared Caddy already runs, validate its project name and update it in place.

```sh
ops/stack caddy up -d --no-build --pull never caddy
ops/smoke caddy
```

Check external TLS, AoM login, downloads and private-path denials. On failure restore the retained proxy. Do not activate AoE yet.

### 2. One shared session producer

Use the private repository's own build and Compose project. No AoE or AoM release script starts this service. Confirm both account entitlements, Guard source, writable UID 10001 directories and distinct consumer volume names. Run the following from the token checkout, keeping its image tag independent of RELEASE.

```sh
export RELIC_IMAGE="relic-token-server:$(git rev-parse --short=12 HEAD)"
export RELIC_ENV_FILE=/etc/stats/relic.env
relic_stack() {
  docker compose --env-file "$RELIC_ENV_FILE" -p relic-token-server -f compose.yaml "$@"
}
relic_stack config --quiet
RELIC_ENV_FILE=/dev/null docker compose --env-file /dev/null -f compose.yaml build relic-token-server
scripts/check-image
```

For a maFile append `-f compose.mafile.yaml` immediately after `-f compose.yaml` in the function. Stop previous writers, including legacy jobs, before starting the service. Keep old writers disabled across restarts.

```sh
relic_stack up -d --no-build --pull never --wait --wait-timeout 180
relic_stack exec -T relic-token-server /app/.venv/bin/python server.py
relic_stack exec -T relic-token-server /app/.venv/bin/python -c 'import server; print({g.title:g.path.stat().st_mtime_ns for g in server.GAMES})'
```

Repeat the timestamp check after renewal. Both must advance. Health only verifies local files. Confirm acceptance through both consumers before final traffic changes. If authentication fails, stop and investigate in the private project. Do not start a second producer.

### 3. AoMStats

Return to the existing AoM release process. Verify the selected version includes the shared Caddy alias and the read-only Athens consumer. Run `./deploy.sh` from its usual release workstation and clean main checkout only when authorized for a normal AoM release. That script owns its version bump, push, build, migrations and remote restart. For a previously built compatible release use the script's version argument. Do not build AoM through this repository or use the AoE release ID for it.

Check the existing AoM deployment's health, current lobby observations after token rotation, queue progress, downloads and regular sign-in. On failure use the AoM release's own rollback path and confirm it cannot start a duplicate proxy or token writer.

## Routine releases

When asked to deploy, run `ops/deploy` on the server from `/apps/aoestats-next`. It deploys the latest `origin/main`. To deploy or roll back to an earlier release, pass its commit, for example `ops/deploy 493bdb6`.

```sh
ops/deploy
```

The command refuses a dirty checkout, a concurrent deploy and any commit that is not on `origin/main`. It fetches and checks out the release, runs `ops/check_topology.py --siblings` and `ops/preflight`, and pulls the data, web and owner images. A missing image means CI never published that commit, and the command stops before touching running services. It then recreates changed services, appends the release, previous release and image digests to `deploys.log` in the configuration directory, prints the rollback command and runs `ops/smoke aoe`. It includes the owner site when that container exists. Configuration defaults to the sibling `stats-config` directory. Set `STATS_CONFIG` to override it.

The command leaves the PostgreSQL service, Redis, the broker, the private codec checkout and the Caddy route unchanged. Compose runs the release's init container before web and workers. Init upgrades to Alembic head, syncs the catalog, refreshes statistics and applies views and grants in one transaction. A failed init rolls back the database changes. Inspect the init logs, resolve the cause and rerun `ops/deploy`. If smoke fails after commit, investigate before any rollback.

The first upgrade works from the previous checkout because its deploy script also starts the new init image. Starting with the updated script, `ops/deploy` also runs `alembic current --check-heads` before recording a successful release. Check schema compatibility before using the printed rollback command. Changing the application SHA never downgrades the database automatically. A release older than `ops/deploy` lacks the command. Return from one with `git switch main && git pull --ff-only && ops/deploy`.

### Civilization mastery

Revision `0004` creates the mastery tables. Revision `0005` tracks freshness. Revision `0006` backfills the private 1v1 experience snapshot and the default reports on the first `ops/deploy`. Bootstrap grants the web role access to grouped results. No separate command or scheduler is required. Allow space for the history sort, indexes, WAL and the previous snapshot during a refresh. Check the snapshot timestamp on Insights and open a civilization from the leaderboard. Confirm that the FAQ link explains specialist share and that gaps show confidence intervals. Narrow selections may only show sample counts.

Revision `0007` adds the default dates to `mastery_summary` and fills them from the existing snapshot without a rebuild. Releases before `0007` select reports by patch alone and would mix the dated rows into the all-patches report. Before rolling the application back past this release, follow the shutdown and rollback procedure below with `alembic downgrade 0006`. It deletes the dated rows and drops the two columns.

For rollback to `0003`, use the shutdown and rollback procedure below with `alembic downgrade 0003`. This drops the derived snapshots, reporting function and extended statistics view. The previous bootstrap recreates the view. It preserves all games and seats.

### Hourly game counts

Revision `0003` scans game history once to populate `game_hour`. It skips pending games so refresh counts each start once. Use the routine release path above. To roll back to revision `0002`, follow the shutdown and rollback steps below with `alembic downgrade 0002`. This removes the hourly summary and its view while preserving daily ranked blocks and match history.

### Daily ranked blocks

Use **one `ops/deploy`** for the forward upgrade. Verify a backup, keep standalone workers stopped and allow a maintenance window with space for PostgreSQL sort files, WAL and replacement blocks. Revision `0001` adopts existing tables in place. Revision `0002` rebuilds ranked blocks once under the statistics lock. It skips pending IDs so the regular refresh can include those games exactly once. Alembic records the revisions automatically. Never manually stamp an unversioned installation.

**Only when rolling back across this migration**, prepare the database before running the printed command. Earlier workers mix days in the same block, and earlier init scripts cannot remove view columns. Check that the target release already supports patch-based ranked blocks. Verify the backup and the target images first. From the current checkout set `PREVIOUS` to the full target SHA and export `STATS_CONFIG` with the deployment's configuration directory. Stop any standalone jobs.

```sh
set -eu
export RELEASE="$(git rev-parse HEAD)"
RELEASE="${PREVIOUS:?}" ops/stack aoe pull init web
if [ -n "$(docker ps -aq --filter label=com.docker.compose.project=aoestats-next-prod \
    --filter label=com.docker.compose.service=admin)" ]; then
  RELEASE="$PREVIOUS" ops/stack owner pull admin
  ops/stack owner stop admin
fi
ops/stack aoe stop beat lobby
ops/stack aoe stop priority maintenance web
ops/stack aoe run --rm --no-deps -T init /app/.venv/bin/alembic downgrade 0001
ops/deploy "$PREVIOUS"
```

The [downgrade to 0001](../backend/migrations/versions/0002_daily_blocks.py) removes the two expanded views and daily metadata in one transaction. It preserves every block, game and pending ID. The previous deployment recreates the views and grants. If deployment fails, keep clients stopped until init succeeds. A subsequent upgrade rebuilds the daily blocks.

## 4. aoestats Next installation and updates

Start here for first installs and for changes outside routine releases. Existing Caddy, AoM and the token server stay running. From the AoE checkout, verify the exact approved SHA, sibling provider revision, backup and host settings. No historical import is part of this operation.

For the first deployment, confirm the DNS, CDN, certificate and rollback plan and authority to move traffic before starting the stack. Prepare to switch traffic in this same deployment window.

```sh
test "$RELEASE" = "$(git rev-parse HEAD)"
python3 ops/check_topology.py --siblings
ops/preflight
ops/stack aoe pull init web
for service in data web
do
  docker image inspect "ghcr.io/jerkeeler/aoestats-next-$service:sha-$RELEASE" --format '{{json .RepoDigests}}'
done
```

Compare digests to the workflow summary before starting. On first install pull the reviewed infrastructure images with `ops/stack aoe pull postgres redis broker`. Coordinate later database and broker upgrades separately. When the optional owner site is needed, pull `ops/stack owner pull admin`, verify its digest and follow [private administration](../PATCHES.md). Stop any previous owner instance before changing its credentials.

```sh
ops/stack aoe up -d --no-build --pull never
ops/stack aoe ps -a
ops/stack aoe exec -T maintenance /app/.venv/bin/python -m aoestats.integrations.relic.provider
```

Expect init to exit zero, one Beat scheduler and the remaining services to stay running. On first install, queue the initial sweep immediately with `ops/stack aoe exec -T maintenance /app/.venv/bin/python -c 'from aoestats.workers.jobs import sweep; sweep.delay()'` unless one is already queued or running. Confirm real games are assigned to the expected patch. Never seed production with fixtures.

```sh
ops/ready
```

This checks lobby freshness, ladder progress, a recently completed match, statistics refresh, overdue work, public responses, private-path denial and Caddy upstream access. On a fresh database, the first real results can take time. Keep the current traffic target until these checks pass, then proceed directly to activation. Updates recreate changed services in place and can briefly interrupt requests.

## Activate and observe

For initial activation or a reviewed route template update, run `ops/edge publish` immediately after readiness passes. If the owner role is enabled, start the owner image before publication. For an existing Caddy instance joining the new network, connect it once with `docker network connect aoestats-owner-proxy server-caddy-caddy-1` when missing. It rechecks readiness, validates the configuration and reloads the shared Caddy proxy. On reload failure the command restores the previous route file. Confirm the route is active and switch the DNS or CDN traffic target as planned. Routine AoE releases leave this route in place.

Run `ops/smoke aoe` immediately after activation or an update. Check both sites externally, including TLS and the www redirect. Confirm statistics, downloads when available, the next scheduled sweep and session renewal for both titles. Record UTC times, image digests, revision set, aggregate health and outstanding checks without credentials. Recheck at 24 hours and after the first weekly export.

For failed initial activation restore prior traffic, drain and run `ops/edge withdraw` and `ops/smoke caddy`. For exposure withdraw immediately. For a failed update, check the [rollback instructions](#routine-releases) and restore the previous private codec revision if it changed. Keep volumes. Escalate any destructive restore decision to the operator.
