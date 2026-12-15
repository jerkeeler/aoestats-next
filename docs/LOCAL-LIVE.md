# Watching ranked lobbies locally

Use this runbook for a **lobby-only watch on the development Mac**. The goal is to observe how quickly newly finished games reach the site. The [standard live stack](../README.md#ranked-collection-in-docker) also reconciles ladder histories. The [server runbook](AGENT-ROLLOUT.md) covers deployment.

## Choose the database before starting anything

| Database on the local PostgreSQL instance | Purpose |
| --- | --- |
| `aoe_lobby` | The existing collection of real lobby observations. Use this for the web server and all ingestion services during a watch. |
| `aoe` | The separate large development dataset and default target in Compose. A scheduled collector can write here independently. |
| `aoe_demo`, `aoe_test`, `aoe_bench` | Generated browser demo, isolated backend tests and synthetic query benchmark, respectively. |

The local helper `private/tailnet/stack` is ignored by Git. It uses the existing PostgreSQL and web cache, a separate Compose project and broker, and the external provider overlay. It disables the ranked sweep in Beat. A fresh clone will lack this helper. Recreate those settings in a private override before using these commands. Plain `docker compose up` uses different defaults.

Configure [local PostgreSQL credentials](../README.md#local-postgresql-credentials) before using Compose. From the repository root, check the existing services, session producer and tailnet route. These commands leave services unchanged.

```sh
docker compose ls -a
docker compose ps
launchctl list | grep aoestats
tailscale serve status
test -x private/tailnet/stack
private/tailnet/stack config --services
docker compose exec -T postgres psql -X -U postgres -d aoe_lobby -c \
  'select current_database(), game_count, updated_at from stats_state'
```

The base PostgreSQL and Redis services must be available for the helper. Reuse the running Age II session producer. The lobby process needs read-only access to the rotating session directory so it sees replacement files. Only the lobby process needs that session in this setup. Check freshness and accepted scans without logging session contents or authenticated URLs.

**Check the merged configuration before running init.** The following prints service names and host, port and database only. Keep the unfiltered output of `config` out of terminals, logs and tickets.

```sh
private/tailnet/stack config --format json | python3 -c '
import json, sys
from urllib.parse import urlsplit
services = json.load(sys.stdin)["services"]
for name in ("init", "web", "lobby", "priority", "maintenance", "beat"):
    env = services[name].get("environment", {})
    print(name)
    for key in ("DATABASE_URL", "REDIS_URL", "CELERY_BROKER_URL"):
        if env.get(key):
            url = urlsplit(env[key])
            print(" ", key, url.hostname, url.port, url.path)
'
```

- Expect `/aoe_lobby` on init, web, lobby, priority and maintenance. Init applies schema changes and provisions PostgreSQL roles. Role passwords are shared across databases in a cluster. Keep the same role credentials when reusing the cluster.
- Match the web cache host and Redis database number on web, priority and maintenance. For example, if web uses `redis://redis:6379/1`, set that same `REDIS_URL` on both workers in the private overlay. A different number silently sends ticker updates to another cache. The PostgreSQL fallback can mask this.
- Use the same separate broker and logical database for lobby, Beat, priority and maintenance. Keep its queue isolated from other databases. Verify the local Beat override disables `ranked-sweep` and leaves `recover-due-ids` enabled.

## Start and verify

Build from the desired checkout when code has changed. Restarting an existing container reuses its image and environment. Apply a changed image or override with Compose `up`.

```sh
private/tailnet/stack build init web
private/tailnet/stack up -d --no-build
private/tailnet/stack ps -a
curl -fsS http://127.0.0.1:5375/api/healthcheck
curl -fsS http://127.0.0.1:5375/api/match-count
```

Expect init to exit successfully. Check that web and lobby become healthy and that Beat, priority, maintenance and broker stay up. Use the tailnet-only URL shown by `tailscale serve status` to check the homepage and both endpoints again. On this workstation Tailscale Serve proxies to `127.0.0.1:5375`. Keep the listener on loopback and the owner site private. A health response proves the site can read `stats_state`. Verify collection separately.

If scans are fresh but unexpectedly empty, check the current build checksums and provider version flags against a known working local scan. A valid session file alone cannot establish that the requests return ranked games. Keep provider-specific overrides private and recheck them after game updates.

## Are workers keeping up?

Run the queries below in `docker compose exec postgres psql -X -U postgres -d aoe_lobby`. Record a baseline, then repeat over the watch. In psql, `\watch 10` repeats the last query every ten seconds. For a fixed start, replace the rolling interval with the recorded UTC timestamp. Keep the same start when comparing cumulative checkpoints.

```sql
select now() as observed_at, now() - scanned_at as scan_age,
       ranked_count as live, game_count as stored, updated_at,
       (select count(*) from pending_game) as awaiting_summary
from stats_state left join live_scan on true;

with window_start as (select now() - interval '30 minutes' as t0)
select count(*) as disappeared,
       count(*) filter (where state = 'done') as resolved,
       count(*) filter (where state = 'pending') as pending,
       count(*) filter (where state = 'failed') as failed,
       count(*) filter (where state = 'ignored') as ignored,
       percentile_cont(0.95) within group (order by stored_at - missing_at)
         filter (where state = 'done') as p95_after_detection
from live_match cross join window_start
where missing_at >= t0;

select state, problem, count(*) as matches,
       count(*) filter (where due <= now()) as due_now,
       min(due) filter (where due <= now()) as oldest_due
from live_match where state in ('pending', 'failed')
group by state, problem order by state, problem;
```

Compare matches that **left** the lobby list with the outcomes for those same IDs. New lobbies can take a long time to finish. A restart can also cause a burst of old lobbies to disappear on the first scan. Record that catch-up separately if measuring steady-state throughput.

| Observation | Interpretation and next check |
| --- | --- |
| Scan age grows past 90 seconds | Check lobby health, session renewal, network and page limits. The queue can be empty while discovery has stalled. |
| Due work grows across samples or is over five minutes late | Check Beat recovery, priority worker errors, broker connectivity and PostgreSQL locks. Inspect `LLEN high_priority` in the configured broker database. Queue depth counts batches and omits in-flight work. |
| Pending rows have future due times | Retries are scheduled. Group by problem and check exhausted attempts. Missing results or invalid game data can lower coverage even when workers are fast. |
| Results are stored but the site looks stale | Compare `stats_state`, `pending_game`, the ticker endpoint and the selected filters. Check Redis targets and the running image. The footer can trail by one minute. |

Report the time window, total departures, outcomes, oldest overdue work and latency together. The percentile measures detection to completion for successful IDs only. It excludes time before detection and unresolved matches. A done ID can refer to an existing game, so use the change in `game_count` to measure newly stored games. [Production readiness](../ops/ready) also requires ladder progress and Caddy, which this local watch omits.

## Restart or stop

For a web-only restart use `private/tailnet/stack restart --no-deps web` and repeat the HTTP checks. For a full stop, stop any monitoring process for this watch, stop new dispatches, let active tasks finish and then stop the broker.

```sh
private/tailnet/stack stop lobby beat web
private/tailnet/stack stop -t 75 priority maintenance
private/tailnet/stack stop broker
private/tailnet/stack ps -a
```

These commands preserve the database, Redis volumes, independent session producer and pre-existing scheduled jobs. Check `stats_state` and `pending_game` again if shutdown interrupted work.
